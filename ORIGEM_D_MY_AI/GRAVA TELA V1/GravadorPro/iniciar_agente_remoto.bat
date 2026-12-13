@echo off
chcp 65001 >nul
title GravadorPro - Agente Remoto
cd /d "%~dp0"

echo ============================================
echo    AGENTE REMOTO - rode NA MAQUINA A SER GRAVADA
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERRO] Python nao encontrado. Instale de python.org e marque "Add to PATH".
    pause
    exit /b 1
)

if not exist "venv\Scripts\python.exe" (
    echo [*] Criando ambiente e instalando o minimo necessario...
    python -m venv venv
    call "venv\Scripts\python.exe" -m pip install --upgrade pip
    call "venv\Scripts\python.exe" -m pip install mss opencv-python numpy
)

set /p SENHA="Defina uma senha para esta sessao: "
set /p PORTA="Porta (Enter = 50007): "
if "%PORTA%"=="" set PORTA=50007

echo.
echo [*] Anote o IP desta maquina (rode 'ipconfig' em outra janela).
echo [*] Iniciando agente na porta %PORTA%...
echo.

call "venv\Scripts\python.exe" core\remoto_agente.py --porta %PORTA% --senha "%SENHA%" --fps 15

pause
