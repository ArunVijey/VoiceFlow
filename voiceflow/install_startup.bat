@echo off
setlocal
set "APPDIR=%~dp0"
if "%APPDIR:~-1%"=="\" set "APPDIR=%APPDIR:~0,-1%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=$env:APPDIR; $lnk=Join-Path ([Environment]::GetFolderPath('Startup')) 'VoiceFlow.lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($lnk); $s.TargetPath=Join-Path $d 'run_hidden.vbs'; $s.WorkingDirectory=$d; $s.Description='VoiceFlow push-to-talk dictation'; $s.Save(); Write-Host ('VoiceFlow will now start at login. Shortcut created: ' + $lnk)"
if errorlevel 1 (echo Failed to create the startup shortcut.& exit /b 1)
endlocal
