# 贡献指南

先说谢谢。这个项目是因为「市面上的工具都要扫码登录别人服务器」才动手写的，
所以下面这几条原则不能让步。

## 🔴 红线（违反直接关 PR / 移除权限）

1. **不得引入任何上传、回传、统计、遥测代码。** 包括但不限于：`requests`、`urllib` 的出站请求，
   第三方 SDK，崩溃上报，埋点。整个程序必须保持「只监听 `127.0.0.1`、只读写本地文件」。
2. **不得提交真实用户数据。** 包括截图、日志、测试用的 `.dat` 样本、`dbkeys.json`、
   任何真实 `wxid` / 昵称 / 群名 / 手机号 / 头像。
   - 需要样本时，请自行构造假的二进制并说明结构
   - 提 issue 附图前，**必须把左侧列表、顶部账号卡片、头像全部打码**
3. **不得增加「读取他人数据」的能力。** 本项目只处理运行者本机上、运行者自己已登录的账号。

## 开发环境

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

调试时用环境变量指定端口，避免和已安装版本抢：

```bash
set WXPHOTO_PORT=7999
python app.py
```

## 代码结构

| 文件 | 职责 | 改动注意 |
|---|---|---|
| `core.py` | 账号发现、密钥派生、名字映射、导出 | 改密钥/解密逻辑前先跑 `python -c "import core"` 自检 |
| `wcdb.py` | SQLCipher 提 key + 逐页解密 | 涉及进程内存读取，改动需在多个微信版本上验证 |
| `server.py` | 本地 HTTP 接口 | 新增接口记得在 `使用说明.md` 里补一行 |
| `web/index.html` | 全部前端（单文件） | 无构建步骤，改完刷新即可 |

## 提交前自检清单

- [ ] `python -c "import ast; ast.parse(open(f, encoding='utf-8').read())"` 全部通过
- [ ] 前端改动用 `node --check` 验过内联 JS
- [ ] `git diff` 里没有真实账号名、路径、密钥、聊天内容
- [ ] `git status` 里没有 `build/`、`dist/`、`installer/`、`dbcache/`、`*.exe`
- [ ] 新依赖已写入 `requirements.txt` 并在 README 提一句

## 提交信息

用 `类型: 简述` 的格式，中文可以：

```
fix: 第 61 张以后的缩略图 404
feat: 同步时间窗口支持近 3 月
docs: 补充 wxgf 头的变长说明
refactor: 抽出 preview_items 的 md5 索引
```

## 关于微信版本

微信升级会改格式。遇到「新版本读不出来」的 issue，请优先要求提交者提供：

- 微信版本号
- `/api/env` 的返回（已不含敏感信息）
- `/api/diag_images` 的返回（含 `sample_head` 十六进制前若干字节）

**不要**直接索要对方的 `dat` 原文件或数据库 —— 那里面是人家的聊天记录。

## 新增平台适配

macOS 适配是受欢迎的 PR，但要注意：

- 数据根在 `~/Library/Containers/com.tencent.xinWeChat/`
- 进程内存读取需要 `task_for_pid`，要签名 + 用户授权
- 路径与文件名规则不同，建议在 `Store` 里做平台分支而不是散落 if

## 行为准则

技术讨论可以直接、可以尖锐，但不要攻击人。对「我要看别人微信」这类需求，
直接拒绝并不做技术解释。
