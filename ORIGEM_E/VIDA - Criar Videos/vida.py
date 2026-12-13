# -*- coding: utf-8 -*-
"""VID&A — o programa de criar vídeos (Claude, 16/11/2026). Abre o servidor local e a JANELA do Windows (pywebview, janela própria com ícone,
sem barra de endereço, igual ao HIPNO·LAB). Sem pywebview, cai no Edge em modo aplicativo (como o CIS).
Fechou a janela = o servidor fecha sozinho.

  pythonw vida.py               abre o VID&A
  python vida.py --sem-janela  só o servidor (http://127.0.0.1:8784)
"""
import os
import socket
import subprocess
import sys
import time
import json
from urllib.request import urlopen, Request

RAIZ = os.path.dirname(os.path.abspath(__file__))
PORTA = int(os.environ.get('VIDA_PORTA', '8784'))
URL = f'http://127.0.0.1:{PORTA}/'
PY_PROJETO = r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\.venv\Scripts\pythonw.exe'
PY_JANELA = r'D:\PROGRAMAS\MY_AI\02_MODELOS_MOTORES_E_GERACAO\AutoHipnose\AutoHipnose\.venv\Scripts\pythonw.exe'
EDGE = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']


def no_ar():
    s = socket.socket(); s.settimeout(0.4)
    try:
        s.connect(('127.0.0.1', PORTA)); return True
    except OSError:
        return False
    finally:
        s.close()


def abrir_janela():
    if os.path.exists(PY_JANELA):
        return subprocess.Popen([PY_JANELA, os.path.join(RAIZ, 'janela.py'), URL], cwd=RAIZ)
    for e in EDGE:
        if os.path.exists(e):
            return subprocess.Popen([e, '--app=' + URL, '--window-size=1600,960', '--start-maximized'])
    import webbrowser
    webbrowser.open(URL)
    return None


def main():
    os.makedirs(os.path.join(RAIZ, 'logs'), exist_ok=True)
    if not no_ar():
        amb = dict(os.environ, VIDA_AUTO_FECHAR='1', PYTHONIOENCODING='utf-8')
        py = PY_PROJETO if os.path.exists(PY_PROJETO) else sys.executable
        saida = open(os.path.join(RAIZ, 'logs', 'servidor_saida.log'), 'a', encoding='utf-8')
        srv = subprocess.Popen([py, '-X', 'utf8', os.path.join(RAIZ, 'servidor.py')], cwd=RAIZ, env=amb, stdout=saida, stderr=saida)
        for _ in range(300):
            if no_ar() or srv.poll() is not None:
                break
            time.sleep(0.2)
        if srv.poll() is not None:
            print('O servidor do VID&A não abriu: veja logs\\servidor_saida.log'); return 1
    if '--sem-janela' in sys.argv:
        print('VID&A no ar em', URL); return 0
    j = abrir_janela()
    if j is not None and os.path.exists(PY_JANELA):
        j.wait()          # janela nativa fechou: desliga o servidor na hora
        try:
            urlopen(Request(URL + 'api/desligar', data=b'{}', headers={'Content-Type': 'application/json'}), timeout=3).read()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
