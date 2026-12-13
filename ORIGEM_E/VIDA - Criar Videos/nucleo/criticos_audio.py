# -*- coding: utf-8 -*-
"""Críticos de ÁUDIO do VID&A (Claude, 18/11/2026; pedido do doug: "o de áudio confere se nos vídeos foi inserido áudio
e se é igual ao do site, se tiver").

O ouvido é o do ORFEU (E:\\ORFEU_TRABALHO\\ORFEU\\ouvido.py, OUVIDO v1, com os parâmetros que ele aprendeu no grafo
orfeu.gep.sqlite): BPM e batidas. Em volta dele, medidas simples (numpy/librosa, sem modelo): presença de som, batidas no
mesmo lugar (F1 com tolerância de 0,1 s), timbre (perfil de 32 faixas mel) e volume ao longo do tempo.
O som do vídeo do site entra só como ALVO de comparação; nada dele é copiado para o vídeo refeito.
Quando o vídeo do site não tem som, os críticos de áudio dão 1 (não há o que comparar).
"""
import importlib.util
import os
import subprocess
import tempfile

import numpy as np

ORFEU = r'E:\ORFEU_TRABALHO\ORFEU\ouvido.py'
SR = 22050
_ouvido = None
_cache = {}


def ouvido_orfeu():
    global _ouvido
    if _ouvido is None:
        try:
            import sys
            pasta = os.path.dirname(ORFEU)
            if pasta not in sys.path:
                sys.path.append(pasta)
            spec = importlib.util.spec_from_file_location('orfeu_ouvido', ORFEU)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            try:
                mod._PARAMS_GRAFO = mod._params_do_grafo()
            except Exception:
                mod._PARAMS_GRAFO = dict(mod.PARAM_PADRAO)
            _ouvido = mod
        except Exception:
            _ouvido = False
    return _ouvido or None


def _ler_som(caminho):
    chave = (caminho, os.path.getmtime(caminho) if os.path.exists(caminho) else 0)
    if chave in _cache:
        return _cache[chave]
    wav = os.path.join(tempfile.gettempdir(), f'vida_som_{abs(hash(chave)) % 10 ** 9}.wav')
    y = None
    try:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', caminho, '-vn', '-ac', '1', '-ar', str(SR), '-t', '120', wav],
                       check=True, timeout=120, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        import wave
        with wave.open(wav, 'rb') as w:
            y = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    except Exception:
        y = None
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass
    m = _medir(y)
    if len(_cache) > 40:
        _cache.clear()
    _cache[chave] = m
    return m


def _medir(y):
    if y is None or len(y) < SR // 4 or float(np.sqrt((y ** 2).mean())) < 1e-3:
        return {'tem_som': False}
    import librosa
    rms = librosa.feature.rms(y=y, hop_length=512)[0]
    on = librosa.onset.onset_strength(y=y, sr=SR, hop_length=512)
    batidas = librosa.frames_to_time(librosa.onset.onset_detect(onset_envelope=on, sr=SR, hop_length=512), sr=SR, hop_length=512)
    mel = librosa.feature.melspectrogram(y=y, sr=SR, n_mels=32, hop_length=1024)
    perfil = np.log1p(mel.mean(axis=1))
    perfil = perfil / (np.linalg.norm(perfil) + 1e-9)
    bpm, fonte = None, ''
    ov = ouvido_orfeu()
    if ov is not None:
        try:
            r = ov.ouvir(y[:SR * 30], getattr(ov, '_PARAMS_GRAFO', None))
            bpm, fonte = float(r['bpm']), 'OUVIDO do ORFEU'
        except Exception:
            bpm = None
    if bpm is None:
        try:
            bpm, fonte = float(np.atleast_1d(librosa.beat.beat_track(onset_envelope=on, sr=SR, hop_length=512)[0])[0]), 'librosa'
        except Exception:
            bpm = None
    return {'tem_som': True, 'db': float(20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-9)), 'rms': rms, 'batidas': batidas,
            'perfil': perfil, 'bpm': bpm, 'fonte_bpm': fonte, 'dur': len(y) / SR}


def _par(s, a):
    return _ler_som(s['caminho']), _ler_som(a['caminho'])


def c_audio_presente(s, a, ctx):
    ms, ma = _par(s, a)
    if not ma['tem_som']:
        return 1.0, 'o vídeo do site não tem som'
    return (1.0, f'tem áudio ({ms["db"]:.0f} dB; o do site {ma["db"]:.0f} dB)') if ms['tem_som'] else (0.0, 'o vídeo do site tem áudio e o refeito NÃO tem')


def c_audio_bpm(s, a, ctx):
    ms, ma = _par(s, a)
    if not ma['tem_som'] or not ma.get('bpm'):
        return 1.0, 'sem ritmo no site para comparar'
    if not ms['tem_som'] or not ms.get('bpm'):
        return 0.0, f'o site tem ritmo de {ma["bpm"]:.0f} BPM e o refeito não tem ritmo'
    r = ms['bpm'] / ma['bpm']
    for fator, nota in ((1, 1.0), (2, 0.7), (0.5, 0.7)):
        if abs(r / fator - 1) <= 0.04:
            return nota, f'BPM {ms["bpm"]:.0f} contra {ma["bpm"]:.0f} do site ({ma.get("fonte_bpm")})' + ('' if fator == 1 else ' (dobro/metade)')
    return max(0.0, 1 - abs(np.log2(r)) * 2), f'BPM {ms["bpm"]:.0f} contra {ma["bpm"]:.0f} do site: ritmo diferente ({ma.get("fonte_bpm")})'


def c_audio_batidas(s, a, ctx):
    ms, ma = _par(s, a)
    if not ma['tem_som'] or len(ma.get('batidas', [])) == 0:
        return 1.0, 'sem batidas no site'
    if not ms['tem_som'] or len(ms.get('batidas', [])) == 0:
        return 0.0, 'nenhuma batida no refeito'
    tol = 0.1
    bs, ba = ms['batidas'], ma['batidas']
    prec = float(np.mean([np.min(np.abs(ba - t)) <= tol for t in bs]))
    rev = float(np.mean([np.min(np.abs(bs - t)) <= tol for t in ba]))
    f1 = 0 if prec + rev == 0 else 2 * prec * rev / (prec + rev)
    return f1, f'batidas no mesmo lugar do site: F1 {f1:.2f} ({len(bs)} contra {len(ba)})'


def c_audio_timbre(s, a, ctx):
    ms, ma = _par(s, a)
    if not ma['tem_som']:
        return 1.0, 'o site não tem som'
    if not ms['tem_som']:
        return 0.0, 'sem som para comparar o timbre'
    c = float(np.dot(ms['perfil'], ma['perfil']))
    return max(0.0, (c - 0.8) / 0.2), f'timbre parecido com o do site: {c:.3f} (1 = igual)'


def c_audio_volume(s, a, ctx):
    ms, ma = _par(s, a)
    if not ma['tem_som']:
        return 1.0, 'o site não tem som'
    if not ms['tem_som']:
        return 0.0, 'sem som'
    n = 200
    rs = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(ms['rms'])), ms['rms'])
    ra = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(ma['rms'])), ma['rms'])
    if rs.std() < 1e-9 or ra.std() < 1e-9:
        return 0.5, 'volume constante: não dá para comparar o desenho'
    r = float(np.corrcoef(rs, ra)[0, 1])
    return max(0.0, r), f'volume ao longo do vídeo segue o do site: correlação {r:.2f}'


CRITICOS = [('áudio presente', c_audio_presente, 1.5), ('áudio: BPM (OUVIDO do ORFEU)', c_audio_bpm, 1.0),
            ('áudio: batidas', c_audio_batidas, 1.0), ('áudio: timbre', c_audio_timbre, 0.7), ('áudio: volume no tempo', c_audio_volume, 0.7)]


def bpm_do_alvo(caminho):
    m = _ler_som(caminho)
    return m.get('bpm') if m.get('tem_som') else None
