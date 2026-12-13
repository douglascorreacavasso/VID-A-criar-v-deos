@echo off
chcp 65001 >nul
title GravadorPro
cd /d "%~dp0"

echo ============================================
echo             GravadorPro - iniciando
echo ============================================
echo.

REM ---- 1) Python existe? ----
where python >nul 2>nul
if errorlevel 1 (
    echo [ERRO] Python nao encontrado no PATH.
    echo Baixe em https://www.python.org/downloads/  ^(marque "Add to PATH"^).
    echo.
    pause
    exit /b 1
)

REM ---- 2) Ambiente virtual existe? ----
if not exist "venv\Scripts\python.exe" (
    echo [*] Criando ambiente virtual...
    python -m venv venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar o venv.
        pause
        exit /b 1
    )
    echo [*] Instalando dependencias ^(so na 1a vez, pode demorar^)...
    call "venv\Scripts\python.exe" -m pip install --upgrade pip
    call "venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
    echo [OK] Ambiente pronto.
    echo.
)

REM ---- 3) ffmpeg? (opcional, so avisa) ----
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [AVISO] ffmpeg nao encontrado. O video sera gravado, mas o AUDIO
    echo         nao sera juntado ao MP4. Para ter audio, instale o ffmpeg:
    echo         winget install ffmpeg      ^(ou baixe em ffmpeg.org^)
    echo.
)

REM ---- 4) Roda o programa ----
echo [*] Abrindo GravadorPro...
call "venv\Scripts\python.exe" main.py

echo.
echo Programa encerrado.
pause
