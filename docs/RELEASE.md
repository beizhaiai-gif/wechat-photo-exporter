# 发布流程

给维护者自己看的。每次出正式版照着走一遍。

## 0. 版本号要改的地方

一共 3 处，容易漏：

| 文件 | 位置 |
|---|---|
| `安装包.iss` | `#define MyAppVersion "1.0.5"` |
| `打包.bat` | 复制安装包那行里的 `_v1.0.5.exe` |
| `CHANGELOG.md` | 新增一节，标题带版本号与日期 |

## 1. 代码自检

```bash
# 语法
python -m compileall -q app.py server.py core.py wcdb.py make_icon.py scripts/guard.py

# 前端内联 JS
python -c "import re,pathlib;h=pathlib.Path('web/index.html').read_text(encoding='utf-8');b=re.findall('<script>(.*?)</script>',h,re.S);pathlib.Path('_inline.js').write_text(chr(10).join(b),encoding='utf-8')"
node --check _inline.js && rm _inline.js
```

## 2. 隐私体检（不可跳过）

```bash
python scripts/guard.py --all --strict
```

必须 0 阻断 0 警告。有警告就逐个看，确认是代码标识符而不是真实账号。

额外人工确认：

- [ ] `git status` 里没有 `build/` `dist/` `installer/` `dbcache/` `*.exe`
- [ ] 没有 `dbkeys.json`、`vmap_*.json`、任何 `.db`
- [ ] 截图是 `docs/demo.html` 渲染的（虚构数据），不是真实界面截屏
- [ ] 新写的文档里没有真实好友名 / 群名 / 手机号 / 路径

## 3. 功能验证

在**真实微信环境**下跑一遍，至少要覆盖：

- [ ] 启动 → 自动同步完成，账号昵称正确
- [ ] 切「全部」窗口，会话数明显增加
- [ ] 打开一个 300 张以上的会话，缩略图**全部**能出（不能只看前几十张）
- [ ] 勾选 3 张导出，落盘在 `图片/YYYY-MM-DD/`，文件头正确
- [ ] 不勾选导出，图片 + 视频都在
- [ ] 关闭重开，绿框/窗口选择能记住

## 4. 打包

```bash
python make_icon.py
python -m PyInstaller --noconfirm --onefile --windowed --name "微信图片整理" ^
  --icon build/icon.ico --add-data "web;web" --collect-all webview --collect-all av ^
  --hidden-import webview.platforms.edgechromium --hidden-import wcdb ^
  --hidden-import zstandard --exclude-module imageio_ffmpeg --exclude-module imageio ^
  --clean app.py
```

Windows 下直接双击 `打包.bat` 也行。

编译安装包：

```bash
"%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" 安装包.iss
```

产物在 `installer/`。**记下 exe 的 md5**，写进 Release 说明。

## 5. 打 tag 与 Release

```bash
git add -A
git commit -m "chore: release v1.0.5"
git tag -a v1.0.5 -m "v1.0.5"
git push origin main --follow-tags
```

GitHub → Releases → Draft a new release：

- Tag 选刚推的 `v1.0.5`
- 标题 `v1.0.5`
- 正文从 `CHANGELOG.md` 对应小节复制
- **附件只传**：`WeChatPhotoExporter-v1.0.5-Setup.exe`
  > 资产名必须是 ASCII。GitHub 上传时会丢弃非 ASCII 字符，`微信图片整理_安装包_v1.0.5.exe` 会变成 `_._v1.0.5.exe`。
- **不要传**：源码 zip（GitHub 自动生成）、`dist/` 里的裸 exe（安装包已含）

写完勾上 `Set as the latest release`。

## 6. 安装包校验

发出去之前，在干净环境（或至少换一个用户目录）装一遍：

```powershell
$p = Start-Process "installer\WeChatPhotoExporter-v1.0.5-Setup.exe" `
  -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/TASKS="desktopicon"' `
  -PassThru -Wait
$p.ExitCode
```

确认：

- [ ] 卸载项出现在「应用和功能」，版本号对
- [ ] 装到 `%LOCALAPPDATA%\Programs\微信图片整理`，无需管理员
- [ ] 快捷方式能启动
- [ ] **卸载后 `%LOCALAPPDATA%\WeChatPhoto` 缓存仍保留**（不要加 `[UninstallDelete]`）

## 7. 常见事故

| 事故 | 原因 | 处理 |
|---|---|---|
| 用户装了新版本还是旧行为 | Inno Setup 覆盖安装时旧进程没退 | 安装脚本已带 `/CLOSEAPPLICATIONS`；手动让用户先退出托盘 |
| 本地改了代码但测试没变 | Windows 上两个 Python 进程能同时 bind 同一端口（`allow_reuse_address`） | 先 `netstat -ano \| findstr :8765` 杀掉旧进程 |
| exe 体积暴涨 | 打包没排除 `imageio` / `imageio_ffmpeg` | 检查 PyInstaller 参数 |
| 杀软报毒 | 读进程内存 + PyInstaller 打包，必然误报 | README 已说明；建议用户加白名单或自行构建 |
