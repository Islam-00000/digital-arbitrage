@echo off
chcp 65001 >nul
set /p NICHE="Введите нишу (например Детейлинг): "
set /p CITY="Введите город (например Казань): "
python "%~dp0vk_niche_parser.py" --query "%NICHE%" --city "%CITY%" --limit 10 --base-url "https://islam-00000.github.io/digital-arbitrage" --out-leads "%~dp0parsed_leads.json" --docs "%~dp0docs" --out "%~dp0output"
echo.
echo Готово! Загрузите обновленную папку docs на GitHub, а сообщения берите из output\outreach_messages.md
start "" "%~dp0output\outreach_messages.md"
pause
