@echo off
rem Builds "AquaMark3 RTX.exe" with the C# compiler that ships with Windows (.NET Framework 4.8).
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /r:System.Management.dll /out:"%~dp0AquaMark3 RTX.exe" /win32icon:"%~dp0aquamark3-rtx.ico" "%~dp0AquaMark3RTX.cs"
