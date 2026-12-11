# 微信图片整理 · WeChat Photo Exporter

> 把微信 4.x 本地缓存里的**原图**和**原视频**，按「好友 / 群 / 日期」批量整理导出。
> 纯本地运行，不联网、不上传、不需要登录任何第三方服务。

<p align="center">
  <a href="#-免责声明"><img src="https://img.shields.io/badge/仅限本人数据-本地离线-blue.svg" alt="local only"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-lightgrey.svg" alt="platform">
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg" alt="python">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="license">
</p>

**中文** | [English](README_EN.md)

---

## ⚠️ 免责声明（先读这段）

本项目**只做一件事**：把**你自己**电脑上、**你自己已登录**的微信客户端已经缓存在本地的图片和视频，整理成看得懂的目录结构。

- ✅ 只读本地文件，全程离线，**没有任何联网上传代码**
- ✅ 不提供、也不会提供「查看他人聊天记录」「远程读取别人微信」的能力
- ❌ 不绕过登录验证，不接触服务器端数据，不能恢复你没下载过的图
- ⚠️ 提取数据库密钥需要读取微信进程内存，这属于逆向工程范畴，可能违反《微信软件许可及服务协议》。**请自行评估风险，后果自负**
- ⚠️ 请勿将本工具用于侵犯他人隐私、商业窃密等任何违法用途

如果你的用途不是「整理自己电脑上的自己的图」，这个项目不适合你。

---

## 为什么会有这个项目

微信 PC 端把图片存成一堆 `xxxxxxxx.dat`，目录名是 `md5(会话)` 的哈希，文件名是随机的。你想找三年前某个群里发过的一张图，只能靠聊天记录一页页往回翻，还不能批量保存。

市面上的同类工具大多要么收费、要么要求扫码登录第三方服务器、要么导出来是一堆打不开的 `.dat`。这个项目的目标是：

1. **认得出人** —— 显示真实昵称、群名，不是 `wxid_xxx`
2. **拿得到原图** —— 优先高清版，跳过缩略图，重复图自动去重
3. **能用** —— 一个 exe 双击就行，不需要装 Python

## 特性

| 能力 | 说明 |
|---|---|
| 真实名字 | 从本地 `contact.db` 取「备注 > 昵称 > 微信号」，群名一样能认 |
| 按日期整理 | 图片按天分组，导出目录也是 `图片/2026-12-07/`，不再是乱序一坨 |
| 只要原图 | 自动在 `_t`（缩略图）和 `_h`（高清）之间挑高清，同内容按 MD5 去重 |
| HEVC 图能解 | 微信用 `wxgf` 存的 HEVC 图（样本中占 23%）在进程内解码，不依赖外部 ffmpeg |
| 视频也能导 | 按「文件大小 + 时间就近」把散在 `msg/video/` 里的 mp4 归回对应会话 |
| 时间窗口 | 近 3 天 / 7 天 / 1 月 / 3 月 / 全部，一键切换重扫 |
| 勾选导出 | 只导你勾的那几张；不勾就全导 |
| 多账号 | 电脑上登过几个微信就列几个，各自独立 |

## 界面

![界面截图](docs/screenshot.svg)

> 截图使用虚构数据渲染（`docs/demo.html` 与 `docs/make_screenshot_svg.py`），不含任何真实用户信息。
> 重新生成：`python docs/make_screenshot_svg.py`

左边是好友/群聊列表（分区、可搜索），右边是选中会话的原图，按日期分组、可勾选导出。

## 快速开始

### 方式一：下载安装包（推荐普通用户）

1. 去 [Releases](../../releases) 下载最新 `微信图片整理_安装包_vX.Y.Z.exe`
2. 双击安装，装到当前用户目录，**不需要管理员权限**
3. 保持微信处于**登录状态**，从开始菜单或桌面打开「微信图片整理」
4. 首次启动会解压 + 首次同步，等 5~10 秒

> 杀毒软件可能报毒。原因：这个程序会读取另一个进程（微信）的内存来提取数据库密钥，行为特征和木马相似。代码全部开源，可自行审计或自己打包。

### 方式二：源码运行（开发者）

```bash
git clone <this-repo>
cd wechat_photo
pip install -r requirements.txt
python app.py            # 原生窗口（WebView2）
# 或
python server.py         # 纯浏览器模式，打开 http://127.0.0.1:8765
```

环境要求：

- Windows 10 / 11（依赖 WebView2，系统自带）
- Python 3.9+
- 微信 PC 版 4.x（3.x 是完全不同的存储格式，不支持）
- 首次提取密钥需要**管理员权限** + 微信处于登录状态

### 自己打包 exe

```bash
pip install pyinstaller
python make_icon.py
pyinstaller --onefile --windowed --name "微信图片整理" --icon build/icon.ico \
  --add-data "web;web" --collect-all webview --collect-all av \
  --hidden-import webview.platforms.edgechromium --hidden-import wcdb \
  --hidden-import zstandard --exclude-module imageio_ffmpeg --exclude-module imageio \
  app.py
```

Windows 下也可以直接双击 `打包.bat`。

## 怎么用

1. **顶部**：每个微信账号一张卡片，显示昵称、头像、会话/图片/视频数。点一下只看这个账号，卡片亮绿框
2. **右上角**：切换同步时间窗口，点一下立即按新范围重扫
3. **左侧**：好友 / 群聊 / 其他分三段列出，各带数量，标题吸顶；可搜索
4. **右侧**：点开会话，图片按日期分组，每张可勾选，顶部能全选/清空
5. **导出**：不勾选 → 导出该会话全部原图 + 视频；勾选了 → 只导勾的那几张图

详细图文说明见 [使用说明.md](使用说明.md)。

### 输出结构

```
导出目录/
└── 某个群名/
    ├── 图片/
    │   ├── 2026-06/20260612_143022_a1b2c3d4.jpg
    │   └── 2026-12/20261201_090511_e5f6a7b8.png
    └── 视频/
        └── 2026-11/20261120_183000_1a4dd70a.mp4
```

## 工作原理

### 1. 找账号与数据根目录

微信 4.x 的数据根通常是 `xwechat_files/`（可能在 `C:\`、`D:\Program Files (x86)\` 等位置）。下面每个子目录是一个登录过的账号，目录名形如：

```
wxid_abcd1234_0a1b     → wxid_abcd1234
alice_4796             → alice
13800138000_0a1b       → 13800138000
```

规则不统一，所以 `wxid_candidates()` 会生成所有可能的 wxid 候选，再逐个自验证（解出来的字节能命中图片魔数才算对）。

### 2. 解数据库（SQLCipher / WCDB）

微信 4.x 的 `contact.db` / `session.db` / `head_image.db` 是 SQLCipher 加密的。流程：

| 步骤 | 做法 |
|---|---|
| 定位密钥 | 扫描微信进程内存，找锚点 `com.Tencent.WCDB.Config.Cipher`，按结构还原 32 字节 raw key |
| 验证 | 用 HMAC 逐页校验，错一页就换下一个候选 |
| 解密 | 逐页 AES-CBC 解密 + reserve 区 XOR，重建成明文 SQLite |
| 缓存 | 明文库缓存到 `%LOCALAPPDATA%\WeChatPhoto\dbcache\`，第二次启动不用再读内存 |

`md5(username)` 正好等于 `msg/attach/` 下的目录名，也等于 `Msg_<hash>` 表名 —— 这是把会话和媒体文件对上的关键。

### 3. 解图片（V2 格式）

```
dat 文件 = [AES-128-ECB 加密的头部] + [未加密的中间段] + [尾部单字节 XOR]
```

- 密钥：`aes_key = MD5(str(code) + wxid)[:16]`，`code` 藏在 `%APPDATA%\Tencent\xwechat\net*\kvcomm\` 的文件名里
- 头部前 6 字节是 `\x07\x08V2\x08\x07`，后面是 `<6sLLx>` 结构，含明文长度
- 尾部 XOR key = `code & 0xFF`

### 4. 关于 wxgf（微信用 HEVC 存的图）

早期版本把 `wxgf` 误判成「微信自研动图格式，需要 `VoipEngine.dll`，解不了」—— **这是错的**。

实测拆开之后很明确：

```
wxgf 文件 = 32~600 字节自定义头 + 标准 HEVC 裸流
```

- 头长度**不固定**（实测 32 / 38 / 40 / 42 / 458 / 601 / 613 字节都有），不能按固定偏移切
- 可靠切法是找 **VPS 起始码** `00 00 00 01 40 01`，从这往后就是合法 HEVC
- 带 alpha 的图有**两段** HEVC：前一段是灰度掩码层（`pix_fmt=gray`），后一段才是彩色主图 —— 取最后一个 ≥2KB 的段
- 全程**单帧**：抽样 64 张全部 `nb_read_frames=1`，没有动图。解第一帧就是原图
- 解码用 **PyAV 在进程内完成**（`av.open(io.BytesIO(payload), format="hevc")`），单张 0.02~0.1s

#### 为什么不用 ffmpeg 子进程（踩坑记录）

一开始是 `subprocess` 调 ffmpeg，开发环境 73/73 全好，打成 exe 后**稳定 34/55 失败**，`rc=5`、`stderr` 全空。排查过程：

| 假设 | 结果 |
|---|---|
| ffmpeg 找不到 | 否，`/api/env` 显示路径正确 |
| stdin 管道在 windowed 下失效 | 改临时文件，仍 rc=5 |
| `CREATE_NO_WINDOW` 冲突 | 最小复现程序四种方式全 rc=0 |
| `_MEIPASS` 污染 PATH，加载错 DLL | PATH 清到只剩 System32，仍 rc=5 |
| **杀软拦截**（360 安全卫士） | **是**。`rc=5` = ERROR_ACCESS_DENIED |

杀软对「PyInstaller 程序频繁拉起外部 exe」这个行为模式会拦截。最小复现程序只调 4 次没事，主程序每张图调一次就触发。

换成 PyAV 进程内解码后彻底绕开：不启动子进程，无从拦截，顺带快了 4~20 倍（0.43s → 0.05s）。代价是 exe 从 32MB 涨到 61MB。

## 已知限制

| 项 | 说明 |
|---|---|
| 未登录账号读不到名字 | 数据库密钥只在该账号**登录时**存在于内存里。已退出的账号会显示「未登录」，图能解但要手认 |
| 视频归属是推断的 | 微信把视频统一放在 `msg/video/<年月>/`，**不按会话分目录**。靠「消息里的文件大小 + 时间就近」匹配。同一视频转发到多个群会同时出现（符合直觉），极少数大小完全相同的不同视频可能错配 |
| 没下载过的原图救不回来 | 微信本地只缓存聊天里**显示过**的质量，没点开过的原图本地根本不存在 |
| 已退群 / 已删好友 | 联系人库里没这个名字，会退回显示 `xxxxx@chatroom` |
| 仅支持微信 4.x | 3.x 存储格式完全不同，不做兼容 |
| 仅支持 Windows | 微信 PC 只有 Windows/macOS，本项目按 Windows 路径实现。macOS 适配需要重写路径与进程读取逻辑（欢迎 PR） |

## FAQ

**Q：会把我图片传到网上吗？**
A：不会。整个项目没有任何 `requests` / `urllib` 的出站请求，服务只监听 `127.0.0.1`。可以自己 grep 验证。

**Q：杀软报毒怎么办？**
A：加白名单，或者自己从源码打包。程序要读微信进程内存，这个行为和木马确实一样，误报是必然的。

**Q：为什么需要管理员权限？**
A：读另一个进程的内存。只在这一步需要，之后靠缓存。

**Q：导出后的图打不开？**
A：极少数是解码失败，会在 `图片/_未解码wxam/` 留原始文件，可以提 issue 附上（注意脱敏）。

**Q：换电脑 / 重装微信还能用吗？**
A：可以，`xwechat_files` 目录拷过去就行。但新机器上仍需登录一次以重新提取密钥。

**Q：能恢复删除的聊天记录吗？**
A：不能，本项目只处理**已经存在于本地缓存**的文件。

## 参与贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)。最关键的一条：**提交前确认没有夹带真实聊天数据、账号名、密钥**。

## 相关文件

```
wechat_photo/
├── app.py               客户端入口（本地服务 + WebView2 原生窗口）
├── server.py            本地 HTTP 服务（接口 + 静态页）
├── core.py              核心：账号发现 / 图片密钥 / 数据库密钥 / 名字映射 / 导出
├── wcdb.py              微信 4.x 数据库解密（内存提 key + 逐页解密）
├── web/index.html       操作界面
├── make_icon.py         生成应用图标
├── 安装包.iss           Inno Setup 打包脚本
├── 打包.bat             一键打包 exe
├── 启动.bat             浏览器模式启动
├── requirements.txt     运行依赖
├── 使用说明.md          面向普通用户的图文说明
└── README.md            本文件
```

## 缓存位置

```
%LOCALAPPDATA%\WeChatPhoto\
├── dbkeys.json          数据库密钥缓存（敏感）
├── dbcache/             解密后的明文数据库，约 100MB（敏感）
├── vmap_<账号>.json     视频归属映射
├── wxam/                HEVC 解码结果缓存
└── WeChatPhoto_tmp/     临时明文消息库（用完立即删）
```

不想要这些明文了，直接删掉整个 `WeChatPhoto` 文件夹，下次启动会重新提取（需要微信处于登录状态）。

## License

[MIT](LICENSE) —— 随便用，出事别找我。

再次提醒：**仅用于整理你自己电脑上你自己的数据。**
