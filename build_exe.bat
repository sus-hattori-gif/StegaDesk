@echo off
REM Builds the standalone Windows app into dist\StegaDesk\StegaDesk.exe
python -m pip install -r requirements-dev.txt
pyinstaller --noconfirm stegadesk.spec
echo.
echo Done. Run dist\StegaDesk\StegaDesk.exe
pause
