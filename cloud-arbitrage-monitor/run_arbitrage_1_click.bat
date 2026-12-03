@echo off
chcp 65001 >nul
echo Запуск 24/7 Арбитраж-монитора...
python "%~dp0arbitrage_monitor.py" --config "%~dp0config.arbitrage.json" --state "%~dp0output\state.json" --out "%~dp0output"
echo.
echo Готово! Откройте output\arbitrage_deals.html
start "" "%~dp0output\arbitrage_deals.html"
pause
