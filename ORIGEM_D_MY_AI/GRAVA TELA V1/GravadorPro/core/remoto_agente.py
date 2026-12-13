# -*- coding: utf-8 -*-
"""
remoto_agente.py  ->  RODA NA MAQUINA REMOTA (a que voce quer gravar).

Ele captura a tela da maquina onde esta rodando e transmite os frames
(JPEG comprimido) por socket para o cliente que se conectar.

Uso na maquina remota:
    python remoto_agente.py --porta 50007 --senha minhasenha --fps 15

Protocolo simples:
    1. cliente conecta e envia a senha (linha terminada em \\n)
    2. agente responde "OK\\n" ou "NO\\n"
    3. agente envia frames em loop:  [4 bytes big-endian = tamanho][jpeg bytes]

Feito para REDE LOCAL / VPN. Nao e um canal criptografado.
Se for atravessar internet, use dentro de uma VPN (WireGuard/ZeroTier/Tailscale).
"""
import socket
import struct
import argparse
import numpy as np

import mss
import cv2


def servir(porta, senha, fps, qualidade, monitor):
    intervalo = 1.0 / max(1, fps)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", porta))
    srv.listen(1)
    print(f"[agente] escutando na porta {porta}. Aguardando cliente...")

    while True:
        conn, addr = srv.accept()
        print(f"[agente] conexao de {addr}")
        try:
            atender(conn, senha, intervalo, qualidade, monitor)
        except (ConnectionResetError, BrokenPipeError):
            print("[agente] cliente desconectou.")
        except Exception as e:
            print(f"[agente] erro: {e}")
        finally:
            conn.close()


def _ler_linha(conn):
    dados = b""
    while not dados.endswith(b"\n"):
        ch = conn.recv(1)
        if not ch:
            break
        dados += ch
        if len(dados) > 256:
            break
    return dados.decode(errors="ignore").strip()


def atender(conn, senha, intervalo, qualidade, monitor):
    import time
    recebida = _ler_linha(conn)
    if recebida != senha:
        conn.sendall(b"NO\n")
        print("[agente] senha invalida. recusado.")
        return
    conn.sendall(b"OK\n")
    print("[agente] autenticado. transmitindo tela...")

    encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), int(qualidade)]
    with mss.mss() as sct:
        mon = sct.monitors[monitor] if monitor < len(sct.monitors) else sct.monitors[1]
        prox = time.time()
        while True:
            img = np.array(sct.grab(mon))
            frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
            ok, buf = cv2.imencode(".jpg", frame, encode_param)
            if not ok:
                continue
            dados = buf.tobytes()
            conn.sendall(struct.pack(">I", len(dados)) + dados)
            prox += intervalo
            dorme = prox - time.time()
            if dorme > 0:
                time.sleep(dorme)
            else:
                prox = time.time()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Agente de captura remota GravadorPro")
    p.add_argument("--porta", type=int, default=50007)
    p.add_argument("--senha", default="muda_essa_senha")
    p.add_argument("--fps", type=int, default=15)
    p.add_argument("--qualidade", type=int, default=80)
    p.add_argument("--monitor", type=int, default=1)
    a = p.parse_args()
    servir(a.porta, a.senha, a.fps, a.qualidade, a.monitor)
