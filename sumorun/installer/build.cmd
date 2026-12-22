@echo off
rem Builds Sumo's Windows installer, build\installer\Sumo-Setup-<version>.exe (sumo-setup.iss: Sumo, and SumoServe as an
rem option). First: sumorun/scripts/stage.py, sumorun/installer/make_art.py and the site build (the two terms texts).
rem   build.cmd /DAppVersion=<Sumo's version> /DSumoBrowserDir=<folder>
rem   (without /DSumoBrowserDir: SumoServe's own setup, SumoServe-Setup-<version>.exe)
rem Inno Setup 7 (free): SUMORUN_ISCC, default D:\sumo-serve-tools\InnoSetup7\ISCC.exe.
setlocal
if "%SUMORUN_ISCC%"=="" set SUMORUN_ISCC=D:\sumo-serve-tools\InnoSetup7\ISCC.exe
"%SUMORUN_ISCC%" /Q %* "%~dp0sumo-setup.iss"
exit /b %ERRORLEVEL%
