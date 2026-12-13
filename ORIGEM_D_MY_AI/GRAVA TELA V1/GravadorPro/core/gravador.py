# -*- coding: utf-8 -*-
"""
gravador.py - Motor de captura.

Captura a tela (ou uma regiao) com mss, opcionalmente sobrepoe a webcam
num canto, grava audio em paralelo e no final junta tudo num MP4.

Fluxo:
  video cru  -> _temp/video.mp4  (cv2, sem audio)
  audio cru  -> _temp/audio.wav  (sounddevice)
  final      -> gravacoes/GRAVACAO_....mp4  (ffmpeg junta os dois)

Se o ffmpeg nao existir, entrega o MP4 so com video e avisa.
"""
import os
import time
import queue
import shutil
import threading
import subprocess
from datetime import datetime

import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import mss
except ImportError:
    mss = None

try:
    import sounddevice as sd
    import soundfile as sf
except (ImportError, OSError):
    # OSError acontece quando a lib do sistema (PortAudio) nao esta presente.
    sd = None
    sf = None


def tem_ffmpeg():
    return shutil.which("ffmpeg") is not None


class Gravador:
    def __init__(self, cfg, pasta_temp, pasta_saida, on_status=None):
        self.cfg = cfg
        self.pasta_temp = pasta_temp
        self.pasta_saida = pasta_saida
        self.on_status = on_status or (lambda msg: None)

        self.gravando = False
        self.pausado = False

        self._thread_video = None
        self._thread_webcam = None
        self._frame_webcam = None
        self._lock_webcam = threading.Lock()
        self._webcam_cap = None

        self._audio_frames = []
        self._audio_stream = None
        self._audio_fs = 44100

        self._arq_video = None
        self._arq_audio = None
        self.arquivo_final = None

        self._t_inicio = 0.0
        self._pausa_acumulada = 0.0
        self._pausa_inicio = 0.0

    # ---------- utilidades ----------
    def _log(self, msg):
        print("[gravador]", msg)
        self.on_status(msg)

    def tempo_decorrido(self):
        if not self.gravando:
            return 0.0
        base = time.time() - self._t_inicio - self._pausa_acumulada
        if self.pausado:
            base -= (time.time() - self._pausa_inicio)
        return max(0.0, base)

    # ---------- controle ----------
    def iniciar(self):
        if self.gravando:
            return
        if cv2 is None or mss is None:
            self._log("ERRO: faltam bibliotecas (opencv-python / mss).")
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._arq_video = os.path.join(self.pasta_temp, f"video_{ts}.mp4")
        self._arq_audio = os.path.join(self.pasta_temp, f"audio_{ts}.wav")
        self.arquivo_final = os.path.join(self.pasta_saida, f"GRAVACAO_{ts}.mp4")

        self.gravando = True
        self.pausado = False
        self._pausa_acumulada = 0.0
        self._t_inicio = time.time()

        # webcam (thread separada para nao travar a captura de tela)
        if self.cfg.get("webcam_ativa"):
            self._iniciar_webcam()

        # audio
        if self.cfg.get("audio_ativo") and sd is not None:
            self._iniciar_audio()
        elif self.cfg.get("audio_ativo"):
            self._log("Audio pedido mas sounddevice ausente -> gravando sem audio.")

        self._thread_video = threading.Thread(target=self._loop_video, daemon=True)
        self._thread_video.start()
        self._log("Gravando...")

    def pausar(self):
        if not self.gravando:
            return
        self.pausado = not self.pausado
        if self.pausado:
            self._pausa_inicio = time.time()
            self._log("Pausado.")
        else:
            self._pausa_acumulada += time.time() - self._pausa_inicio
            self._log("Retomado.")

    def parar(self):
        if not self.gravando:
            return None
        self.gravando = False
        self.pausado = False
        self._log("Finalizando...")

        if self._thread_video:
            self._thread_video.join(timeout=10)
        self._parar_webcam()
        self._parar_audio()

        # junta audio+video se der
        final = self._finalizar()
        self._log(f"Pronto: {final}")
        return final

    # ---------- captura de tela ----------
    def _regiao_ou_monitor(self, sct):
        reg = self.cfg.get("regiao")
        if reg:
            return {"left": reg["left"], "top": reg["top"],
                    "width": reg["width"], "height": reg["height"]}
        idx = self.cfg.get("monitor", 1)
        try:
            return sct.monitors[idx]
        except IndexError:
            return sct.monitors[1]

    def _loop_video(self):
        fps = max(1, int(self.cfg.get("fps", 20)))
        intervalo = 1.0 / fps

        # mss precisa ser instanciado dentro da propria thread
        with mss.mss() as sct:
            mon = self._regiao_ou_monitor(sct)
            largura = mon["width"] - (mon["width"] % 2)   # dimensao par p/ codecs
            altura = mon["height"] - (mon["height"] % 2)

            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            out = cv2.VideoWriter(self._arq_video, fourcc, fps, (largura, altura))
            if not out.isOpened():
                self._log("ERRO: nao consegui abrir o VideoWriter.")
                self.gravando = False
                return

            prox = time.time()
            while self.gravando:
                if self.pausado:
                    time.sleep(0.05)
                    prox = time.time()
                    continue

                img = np.array(sct.grab(mon))          # BGRA
                frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                if frame.shape[1] != largura or frame.shape[0] != altura:
                    frame = cv2.resize(frame, (largura, altura))

                # overlay da webcam
                if self.cfg.get("webcam_ativa"):
                    frame = self._compor_webcam(frame)

                out.write(frame)

                # ritmo constante de fps
                prox += intervalo
                dorme = prox - time.time()
                if dorme > 0:
                    time.sleep(dorme)
                else:
                    prox = time.time()  # atrasou, reseta pra nao acumular

            out.release()

    # ---------- webcam ----------
    def _iniciar_webcam(self):
        try:
            self._webcam_cap = cv2.VideoCapture(self.cfg.get("webcam_indice", 0))
            if not self._webcam_cap.isOpened():
                self._log("Webcam nao abriu -> overlay desligado.")
                self._webcam_cap = None
                return
            self._thread_webcam = threading.Thread(target=self._loop_webcam, daemon=True)
            self._thread_webcam.start()
        except Exception as e:
            self._log(f"Erro webcam: {e}")
            self._webcam_cap = None

    def _loop_webcam(self):
        while self.gravando and self._webcam_cap is not None:
            ok, fr = self._webcam_cap.read()
            if ok:
                with self._lock_webcam:
                    self._frame_webcam = fr
            time.sleep(0.03)

    def _compor_webcam(self, frame):
        with self._lock_webcam:
            cam = None if self._frame_webcam is None else self._frame_webcam.copy()
        if cam is None:
            return frame
        H, W = frame.shape[:2]
        escala = float(self.cfg.get("webcam_escala", 0.20))
        cw = max(80, int(W * escala))
        ch = int(cam.shape[0] * (cw / cam.shape[1]))
        cam = cv2.resize(cam, (cw, ch))
        margem = 20
        pos = self.cfg.get("webcam_pos", "inferior_direito")
        if pos == "inferior_direito":
            x, y = W - cw - margem, H - ch - margem
        elif pos == "inferior_esquerdo":
            x, y = margem, H - ch - margem
        elif pos == "superior_direito":
            x, y = W - cw - margem, margem
        else:
            x, y = margem, margem
        x = max(0, min(x, W - cw)); y = max(0, min(y, H - ch))
        # bordinha
        cv2.rectangle(frame, (x-2, y-2), (x+cw+2, y+ch+2), (255, 255, 255), 2)
        frame[y:y+ch, x:x+cw] = cam
        return frame

    def _parar_webcam(self):
        cap = self._webcam_cap
        self._webcam_cap = None
        if self._thread_webcam:
            self._thread_webcam.join(timeout=3)
        if cap is not None:
            cap.release()

    # ---------- audio ----------
    def _iniciar_audio(self):
        self._audio_frames = []
        try:
            def cb(indata, frames, tinfo, status):
                if self.gravando and not self.pausado:
                    self._audio_frames.append(indata.copy())
            self._audio_stream = sd.InputStream(
                samplerate=self._audio_fs, channels=1,
                device=self.cfg.get("audio_dispositivo"), callback=cb)
            self._audio_stream.start()
        except Exception as e:
            self._log(f"Audio falhou ({e}) -> gravando sem audio.")
            self._audio_stream = None

    def _parar_audio(self):
        if self._audio_stream is not None:
            try:
                self._audio_stream.stop(); self._audio_stream.close()
            except Exception:
                pass
            self._audio_stream = None
            if self._audio_frames and sf is not None:
                try:
                    dados = np.concatenate(self._audio_frames, axis=0)
                    sf.write(self._arq_audio, dados, self._audio_fs)
                except Exception as e:
                    self._log(f"Erro salvando audio: {e}")
                    self._arq_audio = None
            else:
                self._arq_audio = None

    # ---------- mux final ----------
    def _finalizar(self):
        tem_audio = self._arq_audio and os.path.exists(self._arq_audio)
        if tem_audio and tem_ffmpeg():
            cmd = ["ffmpeg", "-y", "-i", self._arq_video, "-i", self._arq_audio,
                   "-c:v", "copy", "-c:a", "aac", "-shortest", self.arquivo_final]
            try:
                subprocess.run(cmd, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._limpar_temp()
                return self.arquivo_final
            except Exception as e:
                self._log(f"ffmpeg falhou ({e}) -> salvando so video.")
        elif tem_audio:
            self._log("ffmpeg ausente -> nao consegui juntar audio. So video.")

        # sem mux: video vira o final
        try:
            shutil.move(self._arq_video, self.arquivo_final)
        except Exception:
            self.arquivo_final = self._arq_video
        self._limpar_temp()
        return self.arquivo_final

    def _limpar_temp(self):
        for p in (self._arq_video, self._arq_audio):
            try:
                if p and os.path.exists(p) and os.path.dirname(p) == self.pasta_temp:
                    if p != self.arquivo_final:
                        os.remove(p)
            except Exception:
                pass
