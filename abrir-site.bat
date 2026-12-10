@echo off
cd /d "%~dp0"
echo Abrindo o site em http://localhost:8000
echo Deixe esta janela aberta. Para desligar, feche a janela.
call npx -y browser-sync start --server dist --files "dist/**/*" --port 8000
pause
