; 微信图片整理 —— Inno Setup 安装包脚本
; 编译：ISCC.exe 安装包.iss

#define MyAppName "微信图片整理"
#define MyAppVersion "1.0.5"
#define MyAppExe "微信图片整理.exe"
#define MyAppPublisher "北斋"

[Setup]
AppId={{8F3A2C71-4B9D-4E6A-9C15-7D2E41A0B3F8}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; 免管理员：装到当前用户的 LocalAppData\Programs
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer
OutputBaseFilename=微信图片整理_安装包_v{#MyAppVersion}
SetupIconFile=build\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
DisableWelcomePage=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Messages]
chinesesimplified.WelcomeLabel1=欢迎安装 [name]
chinesesimplified.WelcomeLabel2=即将在你的电脑上安装 [name]。[name] 会自动识别本机微信账号，把最近三天聊过的好友和群里的原图、原视频导出到你指定的文件夹。%n%n点「下一步」继续。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "dist\{#MyAppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "使用说明.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "立即运行 {#MyAppName}"; Flags: nowait postinstall skipifsilent

; 说明：卸载时故意保留 %LOCALAPPDATA%\WeChatPhoto 缓存（里面是数据库密钥），
; 这样重装后不用微信在线也能直接用。要彻底清理请手动删该文件夹。
