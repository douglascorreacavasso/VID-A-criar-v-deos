# -*- coding: utf-8 -*-
"""
remoto_cliente.py -> RODA NA SUA MAQUINA.

Conecta no agente remoto, recebe os frames da tela dele e grava em MP4.
"""
import os
import socket
import struct
import time
import threading
from datetime import datetime

import numpy as np
import cv2


class ClienteRemoto:
    def __init__(self, host, porta, senha, pasta_saida, fps=15, on_status=None):
        self.host = host
        self.porta = porta
        self.senha = senha
        self.pasta_saida = pasta_saida
        self.fps = fps
        self.on_status = on_status or (lambda m: None)
        self.gravando = False
        self._thread = None
        self.arquivo_final = None

    def _log(self, m):
        print("[cliente]", m)
        self.on_status(m)

    def _recv_exato(self, sock, n):
        buf = b""
        while len(buf) < n:
            parte = sock.recv(n - len(buf))
            if not parte:
                return None
            buf += parte
        return buf

    def iniciar(self):
        if self.gravando:
            return
        self.gravando = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def parar(self):
        self.gravando = False
        if self._thread:
            self._thread.join(timeout=10)
        return self.arquivo_final

    def _loop(self):
        try:
            sock = socket.create_connection((self.host, self.porta), timeout=10)
        except Exception as e:
            self._log(f"Nao conectou em {self.host}:{self.porta} ({e})")
            self.gravando = False
            return

        sock.sendall((self.senha + "\n").encode())
        resp = self._recv_exato(sock, 3)
        if resp != b"OK\n":
            self._log("Autenticacao recusada (senha errada?).")
            sock.close()
            self.gravando = False
            return

        self._log(f"Conectado em {self.host}. Gravando tela remota...")
        out = None
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.arquivo_final = os.path.join(self.pasta_saida, f"REMOTO_{ts}.mp4")

        try:
            while self.gravando:
                cab = self._recv_exato(sock, 4)
                if not cab:
                    break
                tam = struct.unpack(">I", cab)[0]
                dados = self._recv_exato(sock, tam)
                if not dados:
                    break
                frame = cv2.imdecode(np.frombuffer(dados, np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    continue
                if out is None:
                    h, w = frame.shape[:2]
                    w -= w % 2; h -= h % 2
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    out = cv2.VideoWriter(self.arquivo_final, fourcc, self.fps, (w, h))
                    self._dim = (w, h)
                if (frame.shape[1], frame.shape[0]) != self._dim:
                    frame = cv2.resize(frame, self._dim)
                out.write(frame)
        except Exception as e:
            self._log(f"Erro na transmissao: {e}")
        finally:
            if out:
                out.release()
            sock.close()
            self._log(f"Remoto salvo: {self.arquivo_final}")
            self.gravando = False
