@echo off
cd /d "%~dp0"
echo Nigeria road-fatality master panel
echo.
set /p DATA=Paste the full path of your downloads folder and press Enter: 
python run_pipeline.py --data "%DATA%"
if errorlevel 1 py run_pipeline.py --data "%DATA%"
echo.
pause
