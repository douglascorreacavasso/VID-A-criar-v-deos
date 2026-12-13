# -*- coding: utf-8 -*-
"""SOM PELA RECEITA MEDIDA (Claude, 25/11/2026, infraestrutura; sem modelo).

Por quê: nos 24 vídeos do teste A x B de 25/11, o crítico que mais derrubava a réplica era "áudio: volume no tempo"
(média 0,11; pior crítico em 10 de 24), seguido do timbre. O som era montado com efeitos fixos (clique, whoosh, bumbo
num BPM) que não seguem o desenho do som do site. Pedido do doug de 18/11: conferir se o vídeo tem áudio e se é igual ao do site.

O que faz: mede no vídeo do site a RECEITA do som, do mesmo jeito que o estudo mede os cortes:
- desenho do volume no tempo (a cada 0,05 s, de 0 a 1);
- perfil de timbre (energia em 32 faixas mel);
- onde caem as batidas (ataques).
E monta um som NOVO com essa receita: ruído colorido no timbre medido, com o volume seguindo o desenho, e batidas
sintetizadas nos mesmos lugares. Não copia nenhum trecho do áudio do site.
"""
import json
import math
import os
import subprocess
import tempfile

import numpy as np

SR = 22050
HOP_S = 0.05


def _ler(caminho, sr=SR):
    wav = os.path.join(tempfile.gettempdir(), f'vida_somrec_{os.getpid()}.wav')
    try:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', caminho, '-vn', '-ac', '1', '-ar', str(sr), '-t', '180', wav],
                       check=True, timeout=120, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        import wave
        with wave.open(wav, 'rb') as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    except Exception:
        return None
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass


def medir(caminho):
    y = _ler(caminho)
    if y is None or len(y) < SR // 4 or float(np.sqrt((y ** 2).mean())) < 1e-3:
        return None
    import librosa
    hop = int(SR * HOP_S)
    rms = librosa.feature.rms(y=y, frame_length=hop * 2, hop_length=hop)[0]
    env = rms / (rms.max() + 1e-9)
    mel = librosa.feature.melspectrogram(y=y, sr=SR, n_mels=32, hop_length=1024)
    perfil = mel.mean(axis=1)
    on = librosa.onset.onset_strength(y=y, sr=SR, hop_length=512)
    bat = librosa.frames_to_time(librosa.onset.onset_detect(onset_envelope=on, sr=SR, hop_length=512), sr=SR, hop_length=512)
    forca = [float(on[min(len(on) - 1, int(t * SR / 512))]) for t in bat]
    fmax = max(forca) if forca else 1.0
    return {'hop_s': HOP_S, 'env': [round(float(v), 4) for v in env], 'perfil': [float(v) for v in perfil / (perfil.max() + 1e-12)],
            'batidas': [round(float(t), 3) for t in bat], 'forca': [round(v / fmax, 3) for v in forca], 'dur': round(len(y) / SR, 3),
            'db': round(float(20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-9)), 1)}


def do_alvo(pasta_video):
    """lê (ou mede e guarda) estudo/som_receita.json do vídeo do corpus."""
    arq = os.path.join(pasta_video, 'estudo', 'som_receita.json')
    if os.path.exists(arq):
        try:
            return json.load(open(arq, encoding='utf-8'))
        except Exception:
            pass
    r = medir(os.path.join(pasta_video, 'resultado.mp4'))
    if r:
        os.makedirs(os.path.dirname(arq), exist_ok=True)
        with open(arq, 'w', encoding='utf-8') as f:
            json.dump(dict(r, feito_por='nucleo/som_receita.py (Claude, 25/11)'), f, ensure_ascii=False)
    return r


def _ganho_por_bin(perfil, n_fft, sr):
    """32 faixas mel -> ganho em cada frequência da FFT (interpolação nas frequências centrais das faixas)."""
    import librosa
    centros = librosa.mel_frequencies(n_mels=len(perfil) + 2, fmin=0, fmax=sr / 2)[1:-1]
    f = np.linspace(0, sr / 2, n_fft // 2 + 1)
    g = np.interp(f, centros, np.sqrt(np.maximum(np.asarray(perfil, float), 1e-8)))
    return g / (g.max() + 1e-9)


def sintetizar(rec, duracao, sr=44100, semente=5, leito=1.0, batidas=1.0):
    """som novo pela receita. leito = peso do ruído colorido com o volume do site; batidas = peso das batidas nos lugares do site."""
    n = int(duracao * sr) + 1
    x = np.zeros(n, np.float32)
    if not rec:
        return x
    r = np.random.default_rng(semente)
    t = np.arange(n) / sr
    env_t = np.arange(len(rec['env'])) * rec['hop_s']
    env = np.interp(t, env_t, rec['env'], right=rec['env'][-1] if rec['env'] else 0).astype(np.float32)
    if leito > 0:
        n_fft, hop = 2048, 512
        ruido = r.normal(0, 1, n + n_fft).astype(np.float32)
        g = _ganho_por_bin(rec['perfil'], n_fft, sr)
        janela = np.hanning(n_fft).astype(np.float32)
        out = np.zeros(n + n_fft, np.float32)
        soma = np.zeros(n + n_fft, np.float32)
        for a in range(0, n, hop):
            q = np.fft.rfft(ruido[a:a + n_fft] * janela)
            out[a:a + n_fft] += np.fft.irfft(q * g, n_fft).astype(np.float32) * janela
            soma[a:a + n_fft] += janela ** 2
        cor = (out / np.maximum(soma, 1e-3))[:n]
        cor /= (np.sqrt((cor ** 2).mean()) + 1e-9)
        x += cor * env * 0.22 * leito
    if batidas > 0:
        m = int(0.16 * sr)
        tt = np.arange(m) / sr
        g = _ganho_por_bin(rec['perfil'], 2048, sr)
        grave = float(g[:40].mean()) >= float(g[40:200].mean())       # timbre mais grave: batida de bumbo; senão, estalo
        for tb, fz in zip(rec['batidas'], rec.get('forca') or [1.0] * len(rec['batidas'])):
            if tb >= duracao:
                break
            if grave:
                som = np.sin(2 * math.pi * (110 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14)
            else:
                som = r.normal(0, 1, m) * np.exp(-tt * 40)
            a = int(tb * sr)
            k = max(0, min(m, n - a))
            x[a:a + k] += (som[:k] * 0.45 * batidas * (0.4 + 0.6 * fz)).astype(np.float32)
    return x
