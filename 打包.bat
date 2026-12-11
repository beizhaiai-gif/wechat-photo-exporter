@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 重新打包客户端
echo [1/3] 生成图标...
python make_icon.py || goto :fail
echo [2/3] 打包 exe（约 2 分钟）...
python -m PyInstaller --noconfirm --onefile --windowed --name "微信图片整理" ^
  --icon build\icon.ico --add-data "web;web" --collect-all webview --collect-all av ^
  --hidden-import webview.platforms.edgechromium ^
  --hidden-import wcdb --hidden-import zstandard ^
  --exclude-module imageio_ffmpeg --exclude-module imageio --clean app.py || goto :fail
echo [3/3] 打包安装包...
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" (
  "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" 安装包.iss || goto :fail
) else (
  echo   跳过：未找到 Inno Setup 7
)
echo [4/4] 复制到桌面...
copy /y "dist\微信图片整理.exe" "%USERPROFILE%\Desktop\微信图片整理.exe" >nul || goto :fail
copy /y "installer\微信图片整理_安装包_v1.0.5.exe" "%USERPROFILE%\Desktop\" >nul
rem 另存一份 ASCII 名，供 GitHub Release 上传（非 ASCII 名会被 GitHub 丢弃）
copy /y "installer\微信图片整理_安装包_v1.0.5.exe" "installer\WeChatPhotoExporter-v1.0.5-Setup.exe" >nul
echo.
echo 完成。桌面已更新：微信图片整理.exe
pause
exit /b 0

:fail
echo.
echo 打包失败，请查看上面的报错。
pause
exit /b 1
