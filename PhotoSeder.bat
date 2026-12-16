@echo off
rem Double-click to open PhotoSeder in its own window.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" -m photoseder.launcher
) else (
  start "" pythonw -m photoseder.launcher
)
