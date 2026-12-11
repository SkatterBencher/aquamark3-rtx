@echo off
rem Start AquaMark3 RTX. Add -Bench for the automated benchmark (registered AquaMark3 only).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0AquaMark3-RTX.ps1" %*
