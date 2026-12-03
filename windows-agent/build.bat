@echo off
REM Genera KRAIAgentNext.exe en la carpeta dist\ (necesita Python 3.11+ para Windows)
cd /d %~dp0
python -m pip install -r requirements.txt || goto :error
python -m PyInstaller --noconfirm --onefile --name KRAIAgentNext ^
  --hidden-import plugins.lightroom --collect-submodules pynput --add-data "plugins;plugins" ^
  krai_agent.py || goto :error
echo.
echo Listo: dist\KRAIAgentNext.exe
goto :eof
:error
echo Ha fallado la compilacion.
exit /b 1
