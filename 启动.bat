@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 微信图片整理
python app.py
if errorlevel 1 (
  echo.
  echo 启动失败。请确认已安装 Python 3 并在 PATH 中。
  pause
)
