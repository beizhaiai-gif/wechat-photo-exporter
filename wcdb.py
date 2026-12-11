"""微信 4.x 数据库解密核心。

两件事：
  1. 从 Weixin.exe 内存提取 SQLCipher 的 32 字节 raw key（4.1+ Config.Cipher 对象路径）
  2. 用 raw key 逐页解密，产出标准 SQLite 明文文件

SQLCipher 4 页格式（微信所用）：
  页大小 4096，AES-256-CBC，每页尾部保留 80 字节 = IV(16) + HMAC-SHA512(64)
  第 1 页前 16 字节为明文 salt
  HMAC key = PBKDF2-SHA512(enc_key, salt ^ 0x3A, 2, 32)
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac as hmac_mod
import os
import re
import struct
from ctypes import wintypes

PAGE_SZ = 4096
KEY_SZ = 32
SALT_SZ = 16
IV_SZ = 16
HMAC_SZ = 64
RESERVE = 80

FEATURE = b"com.Tencent.WCDB.Config.Cipher"
XOR_MASK = bytes.fromhex(
    "d2c7442458020000004889442450488b"
    "450048844c2448488944254048584c24"
)
LITERAL_RE = re.compile(rb"[xX]'([0-9a-fA-F]{64,192})'")
MAX_ADDR = 0x0000_8000_0000_0000

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _PE32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


class _MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_uint64), ("AllocationBase", ctypes.c_uint64),
                ("AllocationProtect", wintypes.DWORD), ("_p1", wintypes.DWORD),
                ("RegionSize", ctypes.c_uint64), ("State", wintypes.DWORD),
                ("Protect", wintypes.DWORD), ("Type", wintypes.DWORD), ("_p2", wintypes.DWORD)]


_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.ReadProcessMemory.restype = wintypes.BOOL
_k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_uint64, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
_k32.VirtualQueryEx.restype = ctypes.c_size_t
_k32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_uint64,
                                ctypes.POINTER(_MBI), ctypes.c_size_t]
_k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL

MEM_COMMIT = 0x1000
READABLE = {0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80}


# ---------------------------------------------------------------- 进程与内存

def weixin_pids() -> list[tuple[int, int]]:
    """返回 [(pid, working_set)]，按内存降序。"""
    h = _k32.CreateToolhelp32Snapshot(0x2, 0)
    e = _PE32W()
    e.dwSize = ctypes.sizeof(e)
    out = []
    if _k32.Process32FirstW(h, ctypes.byref(e)):
        while True:
            if e.szExeFile.lower() == "weixin.exe":
                ph = _k32.OpenProcess(0x0400 | 0x0010, False, e.th32ProcessID)
                ws = 0
                if ph:
                    pmc = _PMC()
                    pmc.cb = ctypes.sizeof(pmc)
                    if _k32.K32GetProcessMemoryInfo(ph, ctypes.byref(pmc), pmc.cb):
                        ws = pmc.WorkingSetSize
                    _k32.CloseHandle(ph)
                out.append((e.th32ProcessID, ws))
            if not _k32.Process32NextW(h, ctypes.byref(e)):
                break
    _k32.CloseHandle(h)
    return sorted(out, key=lambda x: -x[1])


def _read(h, addr: int, size: int):
    if addr <= 0 or size <= 0 or addr >= MAX_ADDR:
        return None
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    if _k32.ReadProcessMemory(h, addr, buf, size, ctypes.byref(got)):
        return buf.raw[:got.value]
    return None


def _regions(h):
    """枚举可读内存区域 [(base, size)]。"""
    out = []
    addr = 0
    mbi = _MBI()
    while addr < MAX_ADDR:
        if _k32.VirtualQueryEx(h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)) == 0:
            addr += 0x1000
            continue
        size = mbi.RegionSize
        if (mbi.State == MEM_COMMIT and (mbi.Protect & 0xFF) in READABLE
                and not (mbi.Protect & 0x100) and 0 < size < 512 * 1024 * 1024):
            out.append((mbi.BaseAddress, size))
        addr = mbi.BaseAddress + size
    return out


def _iter_chunks(h, regions, chunk=2 * 1024 * 1024, overlap=0):
    for base, size in regions:
        off = 0
        tail, tail_base = b"", base
        while off < size:
            cur = min(chunk, size - off)
            part = _read(h, base + off, cur) or b""
            data = tail + part
            data_base = tail_base
            if data:
                yield data_base, data
                if overlap and len(part) >= overlap:
                    tail = data[-overlap:]
                    tail_base = data_base + len(data) - len(tail)
                else:
                    tail, tail_base = b"", base + off + cur
            else:
                tail, tail_base = b"", base + off + cur
            off += cur


def _u64(data: bytes, off: int) -> int:
    if off < 0 or off + 8 > len(data):
        return 0
    return struct.unpack_from("<Q", data, off)[0]


# ---------------------------------------------------------------- 密钥提取

def _xor_decode(data: bytes) -> bytes:
    return bytes(b ^ XOR_MASK[i % len(XOR_MASK)] for i, b in enumerate(data))


def _key_candidates(blob: bytes) -> list[tuple[str, str | None]]:
    """从 XOR 解码后的 blob 中抠出 (key_hex, salt_hex)。"""
    if not blob or len(blob) > 1024:
        return []
    dec = _xor_decode(blob)
    out, seen = [], set()
    for m in LITERAL_RE.finditer(dec):
        run = m.group(1).decode("ascii").lower()
        starts = [0]
        if len(run) > 96:
            starts.extend(range(0, len(run) - 63, 32))
            starts.append(len(run) - 64)
        for st in dict.fromkeys(starts):
            if st < 0 or st + 64 > len(run):
                continue
            kh = run[st:st + 64]
            try:
                kb = bytes.fromhex(kh)
            except ValueError:
                continue
            if len(set(kb)) < 15:
                continue
            salt = run[st + 64:st + 96] if st + 96 <= len(run) else None
            item = (kh, salt)
            if item not in seen:
                seen.add(item)
                out.append(item)
    return out


def _hmac_key(enc_key: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha512", enc_key, bytes(b ^ 0x3A for b in salt), 2, dklen=32)


def verify_key(enc_key: bytes, page1: bytes) -> bool:
    """用第 1 页 HMAC 校验密钥是否正确。"""
    if len(page1) < PAGE_SZ:
        return False
    salt = page1[:SALT_SZ]
    mac_key = _hmac_key(enc_key, salt)
    body = page1[SALT_SZ:PAGE_SZ - RESERVE + IV_SZ]
    stored = page1[PAGE_SZ - HMAC_SZ:PAGE_SZ]
    hm = hmac_mod.new(mac_key, body, hashlib.sha512)
    hm.update(struct.pack("<I", 1))
    return hm.digest() == stored


def extract_keys(db_files: list[tuple[str, int, str, bytes]], progress=None) -> dict:
    """从微信进程内存提取密钥。

    db_files: [(salt_hex, page1_bytes)]，用于校验。
    返回 {salt_hex: key_hex}
    """
    from Crypto.Cipher import AES  # noqa: F401  确保依赖存在

    remaining = {s for s, _ in db_files}
    found: dict[str, str] = {}
    salts = dict(db_files)

    for pid, _ws in weixin_pids()[:2]:
        if not remaining:
            break
        h = _k32.OpenProcess(0x0400 | 0x0010, False, pid)
        if not h:
            continue
        try:
            regions = _regions(h)
            if progress:
                progress(f"扫描进程 {pid}")
            # 1) 特征串地址
            needles = set()
            for base, data in _iter_chunks(h, regions, overlap=len(FEATURE) - 1):
                pos = data.find(FEATURE)
                while pos >= 0:
                    needles.add(base + pos)
                    pos = data.find(FEATURE, pos + 1)
            if not needles:
                continue
            # 2) 搜 [指针][长度] 对
            patterns = [struct.pack("<Q", a) + struct.pack("<Q", len(FEATURE)) for a in needles]
            for base, data in _iter_chunks(h, regions, overlap=0x80):
                if not remaining:
                    break
                for pat in patterns:
                    pos = data.find(pat)
                    while pos >= 0:
                        qaddr = base + pos
                        node = _read(h, qaddr - 0x10, 0x50)
                        if not node or len(node) < 0x40:
                            pos = data.find(pat, pos + 1)
                            continue
                        if (_u64(node, 0x10) not in needles
                                or _u64(node, 0x18) != len(FEATURE)):
                            pos = data.find(pat, pos + 1)
                            continue
                        cfg = _u64(node, 0x28)
                        if not (0x10000 <= cfg < MAX_ADDR):
                            pos = data.find(pat, pos + 1)
                            continue
                        obj = _read(h, cfg + 0x88, 0x28)
                        if not obj or len(obj) < 0x18:
                            pos = data.find(pat, pos + 1)
                            continue
                        dptr, dlen = _u64(obj, 0x8), _u64(obj, 0x10)
                        if not (0 < dlen <= 1024 and 0x10000 <= dptr < MAX_ADDR):
                            pos = data.find(pat, pos + 1)
                            continue
                        blob = _read(h, dptr, dlen)
                        if not blob or len(blob) != dlen:
                            pos = data.find(pat, pos + 1)
                            continue
                        for kh, salt in _key_candidates(blob):
                            kb = bytes.fromhex(kh)
                            targets = [salt] if salt in remaining else list(remaining)
                            for s in targets:
                                if s in remaining and verify_key(kb, salts[s]):
                                    found[s] = kh
                                    remaining.discard(s)
                                    if progress:
                                        progress(f"密钥命中 {s[:8]}…")
                        pos = data.find(pat, pos + 1)
        finally:
            _k32.CloseHandle(h)
    return found


# ---------------------------------------------------------------- 页解密

def _aes_cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    from Crypto.Cipher import AES
    return AES.new(key, AES.MODE_CBC, iv).decrypt(data)


def decrypt_db_file(src: str, dst: str, enc_key: bytes) -> bool:
    """把加密 db 解成标准 SQLite 文件。"""
    try:
        with open(src, "rb") as f:
            raw = f.read()
    except OSError:
        return False
    if len(raw) < PAGE_SZ:
        return False
    if len(raw) % PAGE_SZ:
        raw = raw[:len(raw) // PAGE_SZ * PAGE_SZ]

    pages = len(raw) // PAGE_SZ
    out = bytearray()
    for i in range(pages):
        page = raw[i * PAGE_SZ:(i + 1) * PAGE_SZ]
        pgno = i + 1
        iv = page[PAGE_SZ - RESERVE:PAGE_SZ - RESERVE + IV_SZ]
        if pgno == 1:
            cipher = page[SALT_SZ:PAGE_SZ - RESERVE]
            plain = _aes_cbc_decrypt(enc_key, iv, cipher)
            out += page[:SALT_SZ] + plain + b"\x00" * RESERVE
            # 第 1 页头部的 salt 用标准 SQLite 头替换
            out[0:16] = b"SQLite format 3\x00"
            # reserve 字节数需写回页头偏移 20
            out[20] = RESERVE
        else:
            cipher = page[:PAGE_SZ - RESERVE]
            plain = _aes_cbc_decrypt(enc_key, iv, cipher)
            out += plain + b"\x00" * RESERVE

    with open(dst, "wb") as f:
        f.write(out)
    return True
