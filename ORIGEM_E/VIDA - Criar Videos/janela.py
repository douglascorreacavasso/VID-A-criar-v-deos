# -*- coding: utf-8 -*-
"""Janela nativa do VID&A (pywebview + WebView2), maximizada, com título e ícone próprios na barra de tarefas.
Roda com o Python da venv do HIPNO·LAB (que tem o pywebview); o resto do programa roda no Python do projeto.
Uso: pythonw.exe janela.py <url>"""
import os
import sys

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8784/'
RAIZ = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'VIDA', 'janela')


def main():
    import webview
    os.makedirs(DADOS, exist_ok=True)
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Douglas.VIDA')
    except Exception:
        pass
    webview.create_window('VID&A · criar vídeos', URL, width=1600, height=960, maximized=True, background_color='#12070d', min_size=(1100, 700))
    icone = os.path.join(RAIZ, 'web', 'vida.ico')
    try:
        webview.start(private_mode=False, storage_path=DADOS, icon=icone if os.path.exists(icone) else None)
    except TypeError:
        webview.start(private_mode=False, storage_path=DADOS)


if __name__ == '__main__':
    main()
    os._exit(0)
