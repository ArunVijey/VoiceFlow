@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command "$lnk=Join-Path ([Environment]::GetFolderPath('Startup')) 'VoiceFlow.lnk'; if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host ('Removed startup shortcut: ' + $lnk + '. VoiceFlow will no longer start at login.') } else { Write-Host 'No startup shortcut found; nothing to remove.' }"
