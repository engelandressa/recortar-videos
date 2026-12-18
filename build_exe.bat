@echo off
setlocal
cd /d "%~dp0"

python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto failed

python -m PyInstaller --noconfirm --clean --onefile --windowed --name RecortadorDeVideos --collect-all imageio_ffmpeg --specpath build --distpath dist --workpath build\temp recortar_video.py
if errorlevel 1 goto failed

echo.
echo Executavel criado em: "%~dp0dist\RecortadorDeVideos.exe"
pause
exit /b 0

:failed
echo.
echo Nao foi possivel gerar o executavel. Verifique os erros acima.
pause
exit /b 1