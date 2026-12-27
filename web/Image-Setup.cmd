@echo off
setlocal
title Dungeon Council - local image generator setup
echo.
echo This optional helper prepares AUTOMATIC1111 Stable Diffusion WebUI.
echo Intended for Windows with a supported NVIDIA GPU. For other hardware,
echo consult the official install guide before proceeding.
echo.
echo It needs Git and Python 3.10, and may download several GB of dependencies
echo and model weights on first start. It uses no admin privileges.
echo It installs in "%LOCALAPPDATA%\LLMDungeonCouncil\image-webui".
echo No existing image installation is changed.
echo.
choice /C YN /M "Proceed with setup or launch the dedicated local WebUI"
if errorlevel 2 exit /b 0
where git >nul 2>nul
if errorlevel 1 goto missing
set "PYTHON_EXE="
for /f "delims=" %%P in ('py -3.10 -c "import sys; print(sys.executable)" 2^>nul') do set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE goto missing
if not exist "%PYTHON_EXE%" goto missing
set "DEST=%LOCALAPPDATA%\LLMDungeonCouncil\image-webui"
if not exist "%DEST%" (
  git clone --depth 1 https://github.com/AUTOMATIC1111/stable-diffusion-webui.git "%DEST%"
  if errorlevel 1 goto failed
)
if not exist "%DEST%\webui.bat" goto failed
git -C "%DEST%" remote get-url origin | findstr /X /C:"https://github.com/AUTOMATIC1111/stable-diffusion-webui.git" >nul
if errorlevel 1 goto failed
echo.
echo Starting WebUI with the API enabled on loopback port 7860.
echo The initial dependency and model installation can take a long time.
echo Leave this console open. Return to Dungeon Council and click Check connection.
echo.
choice /C YN /M "Start the official WebUI now (may download dependencies/models)"
if errorlevel 2 exit /b 0
pushd "%DEST%"
set "PYTHON=%PYTHON_EXE%"
set "COMMANDLINE_ARGS=--api --port 7860"
call webui.bat
popd
pause
exit /b
:missing
echo.
echo Install Git and Python 3.10 with the Windows Python Launcher, then retry.
echo Official guide: https://github.com/AUTOMATIC1111/stable-diffusion-webui#installation-and-running
pause
exit /b 1
:failed
echo.
echo Setup failed or the dedicated folder is not an official WebUI checkout.
echo No existing folder has been removed. Consult the official setup guide.
pause
exit /b 1
