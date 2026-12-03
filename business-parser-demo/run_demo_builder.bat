@echo off
chcp 65001 >nul
echo Генерация микро-демо сайтов и списка контактов...
python "%~dp0parser_and_demo.py" --input "%~dp0sample_businesses.json" --docs "%~dp0docs" --out "%~dp0output"
echo.
echo Готово! Откройте docs\index.html или output\outreach_messages.md
start "" "%~dp0docs\index.html"
pause
