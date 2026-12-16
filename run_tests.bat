@echo off
REM Runs the full test-suite. Real-Qt smoke tests run headless (offscreen).
set QT_QPA_PLATFORM=offscreen
python -m pytest -v
pause
