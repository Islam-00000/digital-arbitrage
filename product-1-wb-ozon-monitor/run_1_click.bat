@echo off
chcp 65001 >nul
echo Запуск WB/Ozon Монитора...
python "%~dp0wb_ozon_monitor.py" --config "%~dp0config.example.json" --state "%~dp0output\state.json" --out "%~dp0output"
echo.
echo Готово! Откройте output\report.csv (для Excel/Google Таблиц) или output\report.html
start "" "%~dp0output\report.html"
pause
