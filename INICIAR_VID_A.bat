@echo off
chcp 65001 >nul
title VID&A – criar vídeos
cd /d "%~dp0ORIGEM_D_MY_AI\GRAVA TELA V1"
call "iniciar.bat" %*
