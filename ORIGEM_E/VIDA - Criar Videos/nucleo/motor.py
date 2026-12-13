# -*- coding: utf-8 -*-
"""Motor de criação do VID&A (Claude, 16/11/2026, infraestrutura). Sem modelo: geometria, cor e som sintetizado.

Recebe um PLANO (cenas com foto, duração, câmera, transição, texto, cor) e escreve um MP4.
- Câmera: aproximar, afastar, panorâmica, inclinar, girar em volta, acompanhar, na mão, vista de cima, parada,
  com curva suave na entrada e na saída (3t² − 2t³, os 12 princípios da animação).
- Profundidade falsa (paralaxe 2,5D): separa a figura do fundo por GrabCut (OpenCV, sem rede treinada) e move as camadas
  em velocidades diferentes; o buraco do fundo é preenchido por inpaint.
- Transições: corte, dissolver, passar pelo preto, clarão, cortina (uma lâmina passa e esconde a troca, como no vídeo do
  ventilador), chicote, deslizar, transformação (mistura com deformação).
- Som: clique, whoosh, batida, zumbido e ambiente sintetizados aqui (numpy); música só se você der o arquivo.
- Codificação híbrida: placa de vídeo (h264_nvenc) quando existe e está livre; senão o processador (libx264). VIDA_GPU=0 força o processador.
Um quadro por vez vai para o ffmpeg pelo cano: a RAM não cresce com a duração.
"""
import math
import os
import subprocess
import time
import wave

import cv2
import numpy as np

CAMERAS = ['fixa', 'zoom_in', 'zoom_out', 'pan', 'tilt', 'orbita', 'travelling', 'na_mao', 'aerea', 'pan_esq', 'tilt_baixo']
TRANSICOES = ['corte', 'dissolver', 'fade_preto', 'flash', 'cortina', 'giro', 'deslizar', 'match_cut']
SFX = ['clique', 'whoosh', 'batida', 'zumbido', 'ambiente', 'sino', 'passos']
LIM_LADO = 2160
LIM_DUR = 180.0
LIM_CENAS = 120
SEM_JANELA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class ErroPlano(ValueError):
    pass


def ffmpeg():
    return os.environ.get('VIDA_FFMPEG', 'ffmpeg')


def suave(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ validação (bancada de ataque: nada passa sem conferir)
def _num(v, padrao, a, b):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return padrao
    if not math.isfinite(x):
        return padrao
    return min(b, max(a, x))


def validar(plano, pastas_permitidas=()):
    if not isinstance(plano, dict):
        raise ErroPlano('o plano precisa ser um objeto')
    f = plano.get('formato') or {}
    if not isinstance(f, dict):
        raise ErroPlano('formato inválido')
    L = int(_num(f.get('largura'), 720, 64, LIM_LADO)) // 2 * 2
    A = int(_num(f.get('altura'), 1280, 64, LIM_LADO)) // 2 * 2
    if max(L, A) / min(L, A) > 4:                      # bancada: 2160x64 derrubava o codificador; proporção máxima 4:1
        if L > A:
            A = max(64, (L // 4) // 2 * 2)
        else:
            L = max(64, (A // 4) // 2 * 2)
    fps = int(_num(f.get('fps'), 24, 6, 60))
    cenas = plano.get('cenas')
    if not isinstance(cenas, list) or not cenas:
        raise ErroPlano('o plano não tem cenas')
    if len(cenas) > LIM_CENAS:
        raise ErroPlano(f'cenas demais (máximo {LIM_CENAS})')
    limpas, total = [], 0.0
    for i, c in enumerate(cenas):
        if not isinstance(c, dict):
            raise ErroPlano(f'cena {i + 1} inválida')
        img = c.get('imagem')
        if img is not None:
            if not isinstance(img, str) or len(img) > 400 or '\x00' in img:
                raise ErroPlano(f'cena {i + 1}: caminho de imagem inválido')
            real = os.path.realpath(img)
            if pastas_permitidas and not any(real.lower().startswith(os.path.realpath(p).lower() + os.sep) or
                                             real.lower() == os.path.realpath(p).lower() for p in pastas_permitidas):
                raise ErroPlano(f'cena {i + 1}: imagem fora das pastas do VID&A')
            if not os.path.isfile(real):
                raise ErroPlano(f'cena {i + 1}: imagem não existe')
            img = real
        cen = c.get('cenario')
        if cen is not None:
            if not isinstance(cen, str) or len(cen) > 400 or '\x00' in cen:
                raise ErroPlano(f'cena {i + 1}: cenário inválido')
            realc = os.path.realpath(cen)
            if pastas_permitidas and not any(realc.lower().startswith(os.path.realpath(p).lower() + os.sep) for p in pastas_permitidas):
                raise ErroPlano(f'cena {i + 1}: cenário fora das pastas do VID&A')
            if not os.path.isfile(realc):
                raise ErroPlano(f'cena {i + 1}: cenário não existe')
            cen = realc
        cam = c.get('camera', 'fixa')
        cam = cam if cam in CAMERAS else 'fixa'
        tr = c.get('transicao', 'corte')
        tr = tr if tr in TRANSICOES else 'corte'
        bruto = c.get('duracao', 3.0)
        try:
            okd = isinstance(bruto, (int, float, str)) and not isinstance(bruto, bool) and math.isfinite(float(bruto))
        except ValueError:
            okd = False
        if not okd:
            raise ErroPlano(f'cena {i + 1}: duração inválida ({str(bruto)[:20]})')
        dur = _num(bruto, 3.0, 0.2, 60.0)
        total += dur
        texto = c.get('texto') or ''
        if not isinstance(texto, str):
            texto = str(texto)
        cor = c.get('cor') if isinstance(c.get('cor'), dict) else {}
        limpas.append({
            'imagem': img, 'duracao': dur, 'camera': cam, 'intensidade': _num(c.get('intensidade'), 0.5, 0.0, 1.0),
            'transicao': tr, 'trans_dur': _num(c.get('trans_dur'), 0.5, 0.0, min(2.0, dur * 0.8)),
            'texto': texto[:160], 'texto_pos': c.get('texto_pos') if c.get('texto_pos') in ('baixo', 'cima', 'meio') else 'baixo',
            'paralaxe': bool(c.get('paralaxe')), 'fundo': c.get('fundo') if isinstance(c.get('fundo'), str) and len(c.get('fundo')) <= 9 else '#101018',
            'cor': {k: _num(cor.get(k), 0.0, -1.0, 1.0) for k in ('temperatura', 'contraste', 'saturacao', 'brilho', 'vinheta', 'grao') if k in cor},
            'tremor': _num(c.get('tremor'), 0.0, 0.0, 1.0), 'cenario': cen,
            'escala_figura': _num(c.get('escala_figura'), 0.82, 0.2, 1.0),
            'manequim': _validar_manequim(c.get('manequim'), i, pastas_permitidas),
            'ator': _validar_ator(c.get('ator'), i, pastas_permitidas),
            'figura_caixa': _validar_caixa(c.get('figura_caixa'), i),
            'rosto': _validar_rosto(c.get('rosto'), i, pastas_permitidas),
            'cor_alvo': _validar_cor_alvo(c.get('cor_alvo')), 'cor_forca': _num(c.get('cor_forca'), 0.8, 0.0, 1.0),
            'balanco': _num(c.get('balanco'), 0.0, 0.0, 1.0),
            'zoom_cenario': _num(c.get('zoom_cenario'), 1.0, 1.0, 2.5), 'cen_y': _num(c.get('cen_y'), 0.5, 0.0, 1.0),
        })
    if total > LIM_DUR:
        raise ErroPlano(f'o vídeo passaria de {LIM_DUR:g} s')
    s = plano.get('som') if isinstance(plano.get('som'), dict) else {}
    sfx = [x for x in (s.get('sfx') or []) if x in SFX][:12] if isinstance(s.get('sfx'), list) else []
    musica = s.get('musica') if isinstance(s.get('musica'), str) else None
    if musica:
        real = os.path.realpath(musica)
        if not os.path.isfile(real) or (pastas_permitidas and not any(real.lower().startswith(os.path.realpath(p).lower() + os.sep) for p in pastas_permitidas)):
            musica = None
        else:
            musica = real
    return {'formato': {'largura': L, 'altura': A, 'fps': fps}, 'cenas': limpas,
            'som': {'sfx': sfx, 'bpm': _num(s.get('bpm'), 0, 0, 200), 'musica': musica, 'volume': _num(s.get('volume'), 0.8, 0, 1),
                    'receita': _validar_receita_som(s.get('receita')), 'leito': _num(s.get('leito'), 1.0, 0, 2),
                    'batidas_peso': _num(s.get('batidas_peso'), 1.0, 0, 2)},
            'qualidade': plano.get('qualidade') if plano.get('qualidade') in ('previa', 'final') else 'previa',
            'ventilador': _validar_vent(plano.get('ventilador'))}


def _validar_receita_som(r):
    """(25/11) receita do som medida no vídeo do site (nucleo/som_receita.py): desenho do volume, timbre em 32 faixas, batidas."""
    if not isinstance(r, dict):
        return None
    def nums(v, lim, a=0.0, b=1e6):
        if not isinstance(v, list):
            return []
        return [float(min(b, max(a, x))) for x in v[:lim] if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]
    env, perfil = nums(r.get('env'), 6000, 0, 1), nums(r.get('perfil'), 32, 0, 1)
    if len(env) < 4 or len(perfil) != 32:
        return None
    bat = nums(r.get('batidas'), 2000, 0, LIM_DUR)
    forca = nums(r.get('forca'), 2000, 0, 1)
    return {'hop_s': _num(r.get('hop_s'), 0.05, 0.01, 1.0), 'env': env, 'perfil': perfil, 'batidas': bat,
            'forca': forca if len(forca) == len(bat) else [1.0] * len(bat)}


def _validar_vent(v):
    if not isinstance(v, dict):
        return None
    tr = [float(x) for x in (v.get('trocas') or [])[:40] if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= LIM_DUR]
    return {'trocas': tr, 't_clique': _num(v.get('t_clique'), 0.85, 0.0, LIM_DUR), 'borrao': _num(v.get('borrao'), 10.0, 0.0, 40.0),
            'angulo_figura': _num(v.get('angulo_figura'), 90.0, 0.0, 360.0)}


def _validar_manequim(m, i, pastas):
    if not m:
        return None
    if not isinstance(m, dict) or not isinstance(m.get('video'), str) or len(m['video']) > 400 or '\x00' in m['video']:
        raise ErroPlano(f'cena {i + 1}: manequim inválido')
    real = os.path.realpath(m['video'])
    if pastas and not any(real.lower().startswith(os.path.realpath(p).lower() + os.sep) for p in pastas):
        raise ErroPlano(f'cena {i + 1}: vídeo do manequim fora das pastas do VID&A')
    if not os.path.isfile(real):
        raise ErroPlano(f'cena {i + 1}: vídeo do manequim não existe')
    return {'video': real, 't0': _num(m.get('t0'), 0.0, 0.0, 600.0), 'vel': _num(m.get('vel'), 1.0, 0.1, 4.0),
            'limiar': _num(m.get('limiar'), 28, 5, 120), 'nucleo': _num(m.get('nucleo'), 5, 1, 21), 'suav': _num(m.get('suav'), 1, 0, 4),
            'modo': m.get('modo') if m.get('modo') in ('linhas', 'rigido') else 'linhas',
            'escala': _num(m.get('escala'), 1.0, 0.3, 2.0), 'dx': _num(m.get('dx'), 0.0, -0.5, 0.5), 'dy': _num(m.get('dy'), 0.0, -0.5, 0.5)}


def _validar_ator(a, i, pastas):
    """(21/11) ator = recorte (PNG com transparência) que se move pela ação do pedido (correndo, andando, pulando...)."""
    if not a:
        return None
    from . import acao as AC
    if not isinstance(a, dict) or not isinstance(a.get('arquivo'), str) or len(a['arquivo']) > 400 or '\x00' in a['arquivo']:
        raise ErroPlano(f'cena {i + 1}: ator inválido')
    real = os.path.realpath(a['arquivo'])
    if pastas and not any(real.lower().startswith(os.path.realpath(p).lower() + os.sep) for p in pastas):
        raise ErroPlano(f'cena {i + 1}: ator fora das pastas do VID&A')
    if not os.path.isfile(real):
        raise ErroPlano(f'cena {i + 1}: ator não existe')
    acao = a.get('acao') if a.get('acao') in AC.VERBOS else None
    return {'arquivo': real, 'acao': acao, 'altura': _num(a.get('altura'), 0.45, 0.1, 0.95),
            'da_esquerda': bool(a.get('da_esquerda', True)), 'conceito': str(a.get('conceito') or '')[:40]}


def _validar_caixa(cx, i):
    """(25/11) figura_caixa = [x0, y0, x1, y1] de 0 a 1 no quadro de saída: onde a pessoa está no vídeo alvo
    (medida por nucleo/figura_cena.py). A roupa recortada (foto de estúdio, sem pedestal) vai ali, no tamanho medido."""
    if not cx:
        return None
    try:
        x0, y0, x1, y1 = [float(v) for v in cx]
    except (TypeError, ValueError):
        raise ErroPlano(f'cena {i + 1}: caixa da figura inválida')
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        raise ErroPlano(f'cena {i + 1}: caixa da figura inválida')
    x0, x1 = sorted((min(1.0, max(0.0, x0)), min(1.0, max(0.0, x1))))
    y0, y1 = sorted((min(1.0, max(0.0, y0)), min(1.0, max(0.0, y1))))
    if x1 - x0 < 0.03 or y1 - y0 < 0.03:
        raise ErroPlano(f'cena {i + 1}: caixa da figura pequena demais')
    return [x0, y0, x1, y1]


def _validar_cor_alvo(c):
    """(26/11) receita de cor da cena (nucleo/cor_receita.py): média e desvio Lab."""
    if not isinstance(c, dict):
        return None
    try:
        m = [float(v) for v in c.get('media')][:3]
        s = [float(v) for v in c.get('desvio')][:3]
    except (TypeError, ValueError):
        return None
    if len(m) != 3 or len(s) != 3 or not all(math.isfinite(v) for v in m + s):
        return None
    return {'media': [min(255.0, max(0.0, v)) for v in m], 'desvio': [min(128.0, max(0.5, v)) for v in s]}


def _validar_rosto(r, i, pastas):
    """(25/11) foto de identidade (retrato) cujo rosto vai na cabeça lisa dos manequins sem rosto."""
    if not r:
        return None
    if not isinstance(r, str) or len(r) > 400 or '\x00' in r:
        raise ErroPlano(f'cena {i + 1}: rosto inválido')
    real = os.path.realpath(r)
    if pastas and not any(real.lower().startswith(os.path.realpath(p).lower() + os.sep) for p in pastas):
        raise ErroPlano(f'cena {i + 1}: foto do rosto fora das pastas do VID&A')
    if not os.path.isfile(real):
        raise ErroPlano(f'cena {i + 1}: foto do rosto não existe')
    return real


_MANEQUINS = {}
_FIGURAS = {}
_FIG_ESTUDIO = {}
_ROSTOS = {}


def _figura_estudio(caminho, rosto=None):
    from . import manequim as MQ
    chave = (caminho, rosto)
    if chave not in _FIG_ESTUDIO:
        if len(_FIG_ESTUDIO) > 24:
            _FIG_ESTUDIO.clear()
        fr = MQ.recortar_estudio(_ler_img(caminho))
        if rosto:
            if rosto not in _ROSTOS:
                _ROSTOS[rosto] = MQ.rosto_da_foto(_ler_img(rosto))
            fr = MQ.vestir_rosto(fr, _ROSTOS[rosto])
        _FIG_ESTUDIO[chave] = fr
    return _FIG_ESTUDIO[chave]


def _por_na_caixa(q, fig, caixa, t=0.0, balanco=0.0):
    """põe a figura BGRA inteira dentro da caixa (proporção mantida, centrada, pés no fundo da caixa), com sombra leve.
    balanco: oscilação pequena de escala/ângulo (respiração), 0 = parada."""
    A, L = q.shape[:2]
    x0, y0, x1, y1 = caixa[0] * L, caixa[1] * A, caixa[2] * L, caixa[3] * A
    fh, fw = fig.shape[:2]
    e = min((y1 - y0) / fh, (x1 - x0) * 1.1 / fw)
    if balanco > 0:
        e *= 1 + 0.015 * balanco * math.sin(2 * math.pi * t * 0.35)
    nw, nh = max(2, int(fw * e)), max(2, int(fh * e))
    f = cv2.resize(fig, (nw, nh), interpolation=cv2.INTER_AREA if e < 1 else cv2.INTER_LINEAR)
    cx, base = (x0 + x1) / 2, y1
    M = np.float32([[1, 0, cx - nw / 2], [0, 1, base - nh]])
    if balanco > 0:
        R = cv2.getRotationMatrix2D((nw / 2, nh), 1.5 * balanco * math.sin(2 * math.pi * t * 0.27), 1.0)
        M = (np.vstack([M, [0, 0, 1]]) @ np.vstack([R, [0, 0, 1]]))[:2].astype(np.float32)
    camada = cv2.warpAffine(f, M, (L, A), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    al = camada[..., 3].astype(np.float32) / 255
    sombra = cv2.GaussianBlur(al, (0, 0), max(2.0, nw / 25))
    sombra = np.roll(np.roll(sombra, max(1, nh // 60), axis=0), max(1, nw // 40), axis=1)[..., None] * 0.35
    out = q.astype(np.float32) * (1 - sombra)
    a = al[..., None]
    return (camada[..., :3].astype(np.float32) * a + out * (1 - a)).astype(np.uint8)


def _manequim(video, limiar=28, nucleo=5, suav=1):
    from . import manequim as MQ
    chave = (video, int(limiar), int(nucleo), int(suav))
    if chave not in _MANEQUINS:
        if len(_MANEQUINS) > 6:
            _MANEQUINS.clear()
        _MANEQUINS[chave] = MQ.extrair(video, limiar=limiar, nucleo=nucleo, suav=suav)
    return _MANEQUINS[chave]


def _figura(caminho):
    from . import manequim as MQ
    if caminho not in _FIGURAS:
        if len(_FIGURAS) > 24:
            _FIGURAS.clear()
        _FIGURAS[caminho] = MQ.recortar_figura(_ler_img(caminho))
    return _FIGURAS[caminho]


# ------------------------------------------------------------------ imagens e camadas
def _ler_img(caminho):
    dados = np.fromfile(caminho, dtype=np.uint8)            # aceita acento no caminho (Windows)
    if dados.size == 0:
        raise ErroPlano(f'a imagem {os.path.basename(caminho)} está vazia (0 bytes)')
    try:
        img = cv2.imdecode(dados, cv2.IMREAD_COLOR)
    except cv2.error:
        img = None
    if img is None:
        raise ErroPlano(f'não consegui ler a imagem {os.path.basename(caminho)}')
    h, w = img.shape[:2]
    if max(h, w) > 4096:
        e = 4096 / max(h, w)
        img = cv2.resize(img, (int(w * e), int(h * e)), interpolation=cv2.INTER_AREA)
    return img


def _cobrir(img, L, A, margem=1.25):
    """corta no centro para a proporção da tela e redimensiona para cobrir L x A com folga (a câmera precisa de sobra para andar).
    Estresse 16/11: uma faixa de 4000x40 virava 62400x624 px e travava; agora o tamanho fica sempre perto de margem x tela."""
    h, w = img.shape[:2]
    alvo = L / A
    if w / h > alvo * 1.02:
        nw = max(2, int(round(h * alvo)))
        x0 = (w - nw) // 2
        img = img[:, x0:x0 + nw]
    elif w / h < alvo / 1.02:
        nh = max(2, int(round(w / alvo)))
        y0 = (h - nh) // 2
        img = img[y0:y0 + nh, :]
    h, w = img.shape[:2]
    e = max(L * margem / w, A * margem / h)
    return cv2.resize(img, (max(2, int(w * e)), max(2, int(h * e))), interpolation=cv2.INTER_AREA if e < 1 else cv2.INTER_CUBIC)


def _cobrir_info(img, L, A, margem=1.25):
    """igual a _cobrir, mas devolve também a matriz 3x3 que leva coordenadas da imagem original para a imagem coberta."""
    h, w = img.shape[:2]
    alvo = L / A
    x0 = y0 = 0
    if w / h > alvo * 1.02:
        nw = max(2, int(round(h * alvo)))
        x0 = (w - nw) // 2
        img = img[:, x0:x0 + nw]
    elif w / h < alvo / 1.02:
        nh = max(2, int(round(w / alvo)))
        y0 = (h - nh) // 2
        img = img[y0:y0 + nh, :]
    h, w = img.shape[:2]
    e = max(L * margem / w, A * margem / h)
    nw, nh = max(2, int(w * e)), max(2, int(h * e))
    T = np.array([[nw / w, 0, -x0 * nw / w], [0, nh / h, -y0 * nh / h], [0, 0, 1]], np.float64)
    return cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if e < 1 else cv2.INTER_CUBIC), T


def _zoom_info(img, zoom, cy):
    """recorta o quarto como o alvo enquadra (zoom no centro, altura cy de 0 a 1). Devolve imagem e matriz 3x3."""
    if zoom <= 1.001:
        return img, np.eye(3)
    h, w = img.shape[:2]
    nw, nh = int(w / zoom), int(h / zoom)
    x0 = (w - nw) // 2
    y0 = int(min(h - nh, max(0, cy * h - nh / 2)))
    return img[y0:y0 + nh, x0:x0 + nw], np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)


_VENTS = {}


def _vent(caminho):
    from . import ventilador as V
    if caminho not in _VENTS:
        if len(_VENTS) > 4:
            _VENTS.clear()
        _VENTS[caminho] = V.preparar(_ler_img(caminho))
    return _VENTS[caminho]


def _fundo_cor(hexcor, L, A):
    try:
        c = hexcor.lstrip('#')
        b, g, r = int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16)
    except Exception:
        b = g = r = 20
    y = np.linspace(0, 1, A, dtype=np.float32)[:, None, None]
    base = np.array([b, g, r], np.float32)[None, None, :]
    img = base * (1.15 - 0.45 * y)
    return np.clip(np.repeat(img, L, axis=1), 0, 255).astype(np.uint8)


def separar_camadas(img):
    """figura x fundo por GrabCut com retângulo central (sem modelo). Devolve (frente BGRA, fundo preenchido)."""
    h, w = img.shape[:2]
    e = 480 / max(h, w)
    p = cv2.resize(img, (max(8, int(w * e)), max(8, int(h * e))))
    mask = np.zeros(p.shape[:2], np.uint8)
    ret = (int(p.shape[1] * 0.12), int(p.shape[0] * 0.08), int(p.shape[1] * 0.76), int(p.shape[0] * 0.86))
    try:
        bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(p, mask, ret, bg, fg, 4, cv2.GC_INIT_WITH_RECT)
        m = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    except cv2.error:
        m = np.zeros(p.shape[:2], np.uint8)
    if m.mean() < 255 * 0.03 or m.mean() > 255 * 0.9:     # separação ruim: sem paralaxe
        return None, img
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
    m = cv2.GaussianBlur(m, (0, 0), max(1.0, w / 400))
    fundo = cv2.inpaint(cv2.resize(img, (p.shape[1], p.shape[0])), cv2.resize((m > 40).astype(np.uint8) * 255, (p.shape[1], p.shape[0])), 5, cv2.INPAINT_TELEA)
    fundo = cv2.resize(fundo, (w, h), interpolation=cv2.INTER_CUBIC)
    frente = np.dstack([img, m])
    return frente, fundo


def compor_no_cenario(figura, cenario, escala=0.82):
    """tira a figura do fundo (GrabCut, sem modelo) e coloca em pé, centrada, sobre o cenário. Sem separação boa, devolve a figura."""
    fr, _ = separar_camadas(figura)
    if fr is None:
        return figura
    ys, xs = np.where(fr[..., 3] > 40)
    if len(ys) < 50:
        return figura
    fr = fr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    H, W = cenario.shape[:2]
    e = (H * escala) / fr.shape[0]
    if fr.shape[1] * e > W * 0.95:
        e = W * 0.95 / fr.shape[1]
    fr = cv2.resize(fr, (max(2, int(fr.shape[1] * e)), max(2, int(fr.shape[0] * e))), interpolation=cv2.INTER_AREA)
    h, w = fr.shape[:2]
    x0, y0 = (W - w) // 2, max(0, H - h - int(H * 0.06))
    out = cenario.copy()
    a = fr[..., 3:4].astype(np.float32) / 255
    sombra = cv2.GaussianBlur(fr[..., 3], (0, 0), max(2, w / 30)).astype(np.float32)[..., None] / 255 * 0.35
    dx, dy = int(w * 0.03), int(h * 0.015)
    reg = out[y0 + dy:y0 + dy + h, x0 + dx:x0 + dx + w].astype(np.float32)
    s = sombra[:reg.shape[0], :reg.shape[1]]
    out[y0 + dy:y0 + dy + reg.shape[0], x0 + dx:x0 + dx + reg.shape[1]] = (reg * (1 - s)).astype(np.uint8)
    reg = out[y0:y0 + h, x0:x0 + w].astype(np.float32)
    aa = a[:reg.shape[0], :reg.shape[1]]
    out[y0:y0 + reg.shape[0], x0:x0 + reg.shape[1]] = (fr[:reg.shape[0], :reg.shape[1], :3].astype(np.float32) * aa + reg * (1 - aa)).astype(np.uint8)
    return out


# ------------------------------------------------------------------ câmera
def matriz_camera(cam, t, inten, L, A, W, H, semente=0):
    """t de 0 a 1 dentro da cena. Devolve a matriz 2x3 que leva a imagem grande (W x H) para a tela (L x A)."""
    s = suave(t)
    k = 0.04 + 0.22 * inten
    escala_base = max(L / W, A / H)
    esc, dx, dy, ang = 1.0, 0.0, 0.0, 0.0
    folga_x, folga_y = (W * escala_base - L) / 2, (H * escala_base - A) / 2
    if cam == 'zoom_in':
        esc = 1 + k * s
    elif cam == 'zoom_out':
        esc = 1 + k * (1 - s)
    elif cam in ('pan', 'pan_esq'):
        dx = (folga_x * 0.9) * (1 - 2 * s) * (1 if cam == 'pan' else -1)
        esc = 1.0 + 0.02
    elif cam in ('tilt', 'tilt_baixo'):
        dy = (folga_y * 0.9) * (1 - 2 * s) * (1 if cam == 'tilt' else -1)
        esc = 1.02
    elif cam == 'orbita':
        ang = (-6 + 12 * s) * (0.4 + inten)
        esc = 1.08 + 0.05 * s
        dx = folga_x * 0.4 * math.sin(s * math.pi)
    elif cam == 'travelling':
        dx = folga_x * 0.7 * (1 - 2 * s)
        esc = 1.03 + k * 0.4 * s
    elif cam == 'aerea':
        ang = 8 * (s - 0.5) * (0.3 + inten)
        esc = 1.1 + 0.1 * s
    if cam == 'na_mao' or semente:
        r = np.random.default_rng(semente or 7)
        fase = r.uniform(0, 6.28, 4)
        tt = t * 6
        dx += folga_x * 0.08 * (math.sin(tt * 1.7 + fase[0]) + 0.5 * math.sin(tt * 3.1 + fase[1]))
        dy += folga_y * 0.08 * (math.sin(tt * 1.3 + fase[2]) + 0.5 * math.sin(tt * 2.9 + fase[3]))
        ang += 0.6 * math.sin(tt * 1.1 + fase[0])
        esc = max(esc, 1.06)
    e = escala_base * esc
    M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, e)
    M[0, 2] += L / 2 - W / 2 + dx
    M[1, 2] += A / 2 - H / 2 + dy
    return M


class Cena:
    def __init__(self, c, L, A, idx):
        self.c, self.L, self.A, self.idx = c, L, A, idx
        if c['imagem']:
            img = _ler_img(c['imagem'])
        else:
            img = _fundo_cor(c['fundo'], L, A)
        self.frente = None
        self.man = None
        self.vent = None
        self.T_cen = None
        cen = None
        if c.get('cenario'):
            if c.get('_vent'):
                self.vent = _vent(c['cenario'])
                cen = self.vent['limpo']              # quarto sem as pás paradas: as pás de verdade giram por cima
            else:
                cen = _ler_img(c['cenario'])
            cen, Tz = _zoom_info(cen, c.get('zoom_cenario', 1.0), c.get('cen_y', 0.5))
            self.T_cen = Tz
        self.fig_caixa = None
        if c.get('figura_caixa') and c['imagem'] and not c.get('manequim'):
            # (25/11) roupa inteira recortada (sem pedestal) no lugar e tamanho medidos no alvo; o fundo é o quarto
            self.fig_caixa = _figura_estudio(c['imagem'], c.get('rosto'))
            img = cen if cen is not None else _fundo_cor(c['fundo'], L, A)
        elif c.get('manequim') and c['imagem']:
            # técnica do manequim: o fundo é o cenário (ou a cor); a foto vira a "superfície" vestida na silhueta que se mexe
            mq = c['manequim']
            self.man = _manequim(mq['video'], mq['limiar'], mq['nucleo'], mq['suav'])
            self.fig = _figura(c['imagem'])
            img = cen if cen is not None else _fundo_cor(c['fundo'], L, A)
        elif cen is not None and c['imagem']:
            img = compor_no_cenario(img, cen, c.get('escala_figura', 0.82))
        elif cen is not None:
            img = cen
        if c['paralaxe'] and c['imagem']:
            fr, fu = separar_camadas(img)
            if fr is not None:
                self.frente = _cobrir(fr, L, A, 1.18)
                img = fu
        if self.T_cen is not None:
            self.img, Tc = _cobrir_info(img, L, A, 1.3)
            self.T_cen = Tc @ self.T_cen                 # quarto cheio -> imagem coberta
        else:
            self.img = _cobrir(img, L, A, 1.3)
        self.cor = c['cor']
        self.ator = None
        if c.get('ator'):
            fig = cv2.imread(c['ator']['arquivo'], cv2.IMREAD_UNCHANGED)
            if fig is not None and fig.ndim == 3 and fig.shape[2] == 4:
                # os quadros do motor são BGR (como o OpenCV lê): o ator fica em BGRA
                ys, xs = np.nonzero(fig[..., 3] > 20)
                if len(ys):
                    fig = fig[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
                    e = A * c['ator']['altura'] / fig.shape[0]
                    self.ator = cv2.resize(fig, (max(4, int(fig.shape[1] * e)), max(4, int(fig.shape[0] * e))), interpolation=cv2.INTER_AREA)

    def _por_ator(self, q, t):
        from . import acao as AC
        a = self.c['ator']
        fig = self.ator
        h, w = fig.shape[:2]
        cx, base_y, ang, sx, sy = AC.posicao(a['acao'], t, self.L, self.A, w, h, self.c['duracao'], a['da_esquerda'])
        if not a['da_esquerda'] or a['acao'] == 'girando' and sx < 0:
            fig = fig[:, ::-1]
        sx = abs(sx) if abs(sx) > 0.05 else 0.05
        lado = int(max(w, h) * 1.6)
        M = cv2.getRotationMatrix2D((w / 2, h), ang, 1.0)
        M[0] *= sx
        M[1] *= sy
        M[0, 2] += cx - w / 2 * sx - (w / 2) * (1 - sx) * 0
        M[1, 2] += base_y - h * sy
        # sombra no chão (elipse) antes da figura
        if a['acao'] not in ('voando', 'nadando'):
            chao = int(self.A * 0.93)
            alt = max(0.0, chao - base_y) / max(1.0, h)
            sh = q.copy()
            cv2.ellipse(sh, (int(cx), chao), (max(3, int(w * 0.32 * (1 - alt))), max(2, int(h * 0.025))), 0, 0, 360, (0, 0, 0), -1)
            q = cv2.addWeighted(sh, 0.35, q, 0.65, 0)
        camada = cv2.warpAffine(fig, M, (self.L, self.A), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        al = camada[..., 3:4].astype(np.float32) / 255.0
        return (camada[..., :3].astype(np.float32) * al + q.astype(np.float32) * (1 - al)).astype(np.uint8)

    def quadro(self, t):
        c = self.c
        H, W = self.img.shape[:2]
        sem = (self.idx + 1) * 13 if c['tremor'] > 0 else 0
        M = matriz_camera(c['camera'], t, c['intensidade'], self.L, self.A, W, H, sem if c['camera'] != 'na_mao' else (self.idx + 1) * 13)
        q = cv2.warpAffine(self.img, M, (self.L, self.A), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if self.frente is not None:
            h2, w2 = self.frente.shape[:2]
            M2 = matriz_camera(c['camera'], t, c['intensidade'] * 0.45, self.L, self.A, w2, h2, 0)
            fr = cv2.warpAffine(self.frente, M2, (self.L, self.A), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            a = fr[..., 3:4].astype(np.float32) / 255
            q = (fr[..., :3].astype(np.float32) * a + q.astype(np.float32) * (1 - a)).astype(np.uint8)
        if self.man is not None:
            mq = c['manequim']
            seg = mq['t0'] + t * c['duracao'] * mq['vel']
            k = min(len(self.man['mascaras']) - 1, int(seg * self.man['fps']))
            m = self.man['mascaras'][k]
            if mq['escala'] != 1 or mq['dx'] or mq['dy']:
                h0, w0 = m.shape
                Mm = cv2.getRotationMatrix2D((w0 / 2, h0), 0, mq['escala'])
                Mm[0, 2] += mq['dx'] * w0
                Mm[1, 2] += mq['dy'] * h0
                m = cv2.warpAffine(m, Mm, (w0, h0), flags=cv2.INTER_NEAREST)
            from . import manequim as MQ
            q = MQ.compor(q, MQ.vestir(self.fig, m, (self.L, self.A), mq.get('modo', 'linhas')))
        if self.fig_caixa is not None:
            q = _por_na_caixa(q, self.fig_caixa, c['figura_caixa'], c.get('_inicio', 0.0) + t * c['duracao'], c.get('balanco', 0.0))
        if self.vent is not None and self.T_cen is not None:
            from . import ventilador as V
            info = c['_vent']
            tg = c.get('_inicio', 0.0) + t * c['duracao']
            ang = V.angulo(info['nos'], tg)
            dang = abs(V.angulo(info['nos'], tg + 1 / 24) - ang)
            M3 = np.vstack([M, [0, 0, 1]])
            q = V.desenhar(q, self.vent, ang, M3 @ self.T_cen, min(info['borrao'], dang * 1.5))
        if self.ator is not None:
            q = self._por_ator(q, t)
        if c.get('cor_alvo'):
            from . import cor_receita
            if getattr(self, '_cor_fonte', None) is None:
                self._cor_fonte = cor_receita.estat_cena(q)      # mapa fixo da cena (medido no 1º quadro pedido)
            q = cor_receita.aplicar(q, c['cor_alvo'], c.get('cor_forca', 0.8), self._cor_fonte)
        if self.cor:
            q = aplicar_cor(q, self.cor, t, self.idx)
        return q


# ------------------------------------------------------------------ cor
def aplicar_cor(q, cor, t=0.0, semente=0):
    f = q.astype(np.float32)
    if cor.get('brilho'):
        f += cor['brilho'] * 60
    if cor.get('contraste'):
        f = (f - 128) * (1 + cor['contraste'] * 0.6) + 128
    if cor.get('temperatura'):
        k = cor['temperatura'] * 28
        f[..., 2] += k
        f[..., 0] -= k
    if cor.get('saturacao'):
        g = f.mean(axis=2, keepdims=True)
        f = g + (f - g) * (1 + cor['saturacao'])
    if cor.get('vinheta'):
        h, w = f.shape[:2]
        y, x = np.ogrid[-1:1:complex(0, h), -1:1:complex(0, w)]
        v = 1 - max(0.0, cor['vinheta']) * 0.65 * np.clip(x * x + y * y, 0, 2) / 2
        f *= v[..., None]
    if cor.get('grao'):
        r = np.random.default_rng(int(t * 1000) + semente)
        f += r.normal(0, abs(cor['grao']) * 18, f.shape[:2])[..., None]
    return np.clip(f, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ texto (PIL: nada de texto passando pelo ffmpeg)
_FONTE = None


_FONTES = {}


def _fonte(tam):
    if tam not in _FONTES:
        _FONTES[tam] = _fonte_ler(tam)
    return _FONTES[tam]


def _fonte_ler(tam):
    from PIL import ImageFont
    for nome in ('segoeuib.ttf', 'seguisb.ttf', 'arialbd.ttf', 'arial.ttf'):
        p = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', nome)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, tam)
            except OSError:
                continue
    return ImageFont.load_default()


def escrever(q, texto, pos='baixo', alfa=1.0):
    if not texto or alfa <= 0:
        return q
    from PIL import Image, ImageDraw
    A, L = q.shape[:2]
    tam = max(14, int(min(L, A) * 0.06))
    fonte = _fonte(tam)
    img = Image.fromarray(cv2.cvtColor(q, cv2.COLOR_BGR2RGB))
    camada = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    linhas, atual = [], ''
    for pal in texto.split():
        prova = (atual + ' ' + pal).strip()
        if d.textlength(prova, font=fonte) > L * 0.86 and atual:
            linhas.append(atual)
            atual = pal
        else:
            atual = prova
    if atual:
        linhas.append(atual)
    linhas = linhas[:4]
    alt = int(tam * 1.25) * len(linhas)
    y0 = {'baixo': int(A * 0.80) - alt, 'cima': int(A * 0.10), 'meio': (A - alt) // 2}[pos]
    a = int(255 * alfa)
    for i, ln in enumerate(linhas):
        w = d.textlength(ln, font=fonte)
        x, y = (L - w) / 2, y0 + i * int(tam * 1.25)
        d.text((x, y), ln, font=fonte, fill=(255, 255, 255, a), stroke_width=max(2, tam // 12), stroke_fill=(0, 0, 0, int(a * 0.85)))
    img = Image.alpha_composite(img.convert('RGBA'), camada).convert('RGB')
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


# ------------------------------------------------------------------ transições
def transicao(tipo, a, b, p, semente=0):
    """p de 0 a 1 dentro da transição: a = cena que sai, b = cena que entra."""
    s = suave(p)
    if tipo == 'corte':
        return b if p >= 0.5 else a
    if tipo == 'dissolver':
        return cv2.addWeighted(a, 1 - s, b, s, 0)
    if tipo == 'fade_preto':
        return (a * (1 - min(1, s * 2))).astype(np.uint8) if s < 0.5 else (b * min(1, (s - 0.5) * 2)).astype(np.uint8)
    if tipo == 'flash':
        branco = np.full_like(a, 255)
        return cv2.addWeighted(a, 1 - min(1, s * 2), branco, min(1, s * 2), 0) if s < 0.5 else cv2.addWeighted(branco, 1 - (s - 0.5) * 2, b, (s - 0.5) * 2, 0)
    if tipo == 'cortina':
        # uma lâmina escura atravessa a tela na diagonal; atrás dela a cena já trocou (esconde a troca, como a pá do ventilador)
        A, L = a.shape[:2]
        y, x = np.mgrid[0:A, 0:L].astype(np.float32)
        diag = (x / L + y / A) / 2                       # 0 no canto de cima à esquerda, 1 no de baixo à direita
        frente = -0.35 + 1.7 * s                          # posição da lâmina
        larg = 0.28
        mostra_b = diag < frente - larg / 2
        out = np.where(mostra_b[..., None], b, a)
        lam = np.abs(diag - frente) < larg / 2
        tom = (40 + 25 * np.cos((diag - frente) / larg * math.pi)).astype(np.uint8)
        lamina = np.dstack([tom * 0.55, tom * 0.75, tom]).astype(np.uint8)
        out = np.where(lam[..., None], lamina, out)
        return cv2.GaussianBlur(out, (0, 0), 0.8)
    if tipo == 'giro':
        k = int(3 + 40 * math.sin(p * math.pi))
        base = a if p < 0.5 else b
        ker = np.zeros((1, k), np.float32)
        ker[0, :] = 1 / k
        borr = cv2.filter2D(base, -1, ker)
        L = a.shape[1]
        des = int((p - 0.5) * L * 0.3)
        return np.roll(borr, des, axis=1)
    if tipo == 'deslizar':
        L = a.shape[1]
        d = int(L * s)
        out = np.empty_like(a)
        out[:, :L - d] = a[:, d:]
        out[:, L - d:] = b[:, :d]
        return out
    if tipo == 'match_cut':
        A, L = a.shape[:2]
        e = 1 + 0.15 * math.sin(p * math.pi)
        M = cv2.getRotationMatrix2D((L / 2, A / 2), 4 * math.sin(p * math.pi), e)
        aa = cv2.warpAffine(a, M, (L, A), borderMode=cv2.BORDER_REFLECT)
        bb = cv2.warpAffine(b, M, (L, A), borderMode=cv2.BORDER_REFLECT)
        return cv2.addWeighted(aa, 1 - s, bb, s, 0)
    return b if p >= 0.5 else a


# ------------------------------------------------------------------ som
def sintetizar_som(plano, inicios, duracao, caminho, sr=44100):
    n = int(duracao * sr) + 1
    x = np.zeros(n, np.float32)
    r = np.random.default_rng(11)
    s = plano['som']
    t = np.arange(n) / sr

    def pos(seg):
        return int(max(0, min(duracao, seg)) * sr)

    for ini, cena in zip(inicios[1:], plano['cenas'][1:]):
        if 'whoosh' in s['sfx'] and cena['transicao'] != 'corte':
            m = int(0.45 * sr)
            ruido = r.normal(0, 1, m).astype(np.float32)
            env = np.sin(np.linspace(0, math.pi, m)) ** 2
            # varredura: média móvel com janela que encolhe = filtro passa-baixa subindo
            som = np.convolve(ruido, np.ones(9) / 9, mode='same') * env * 0.35
            a = pos(ini - cena['trans_dur'] / 2)
            x[a:a + m] += som[:max(0, min(m, n - a))]
        if 'sino' in s['sfx']:
            m = int(0.8 * sr)
            tt = np.arange(m) / sr
            som = (np.sin(2 * math.pi * 880 * tt) + 0.4 * np.sin(2 * math.pi * 1320 * tt)) * np.exp(-tt * 5) * 0.18
            a = pos(ini)
            x[a:a + m] += som[:max(0, min(m, n - a))]
    if 'clique' in s['sfx']:
        m = int(0.03 * sr)
        clique = (r.normal(0, 1, m) * np.exp(-np.arange(m) / (sr * 0.004))).astype(np.float32) * 0.5
        for ini in inicios[:1] + [i + 0.0 for i in inicios[1:2]]:
            a = pos(ini + 0.3)
            x[a:a + m] += clique[:max(0, min(m, n - a))]
    if 'batida' in s['sfx'] or s['bpm']:
        bpm = s['bpm'] or 92
        m = int(0.18 * sr)
        tt = np.arange(m) / sr
        bumbo = np.sin(2 * math.pi * (110 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14) * 0.5
        k = 0.0
        while k < duracao:
            a = pos(k)
            x[a:a + m] += bumbo[:max(0, min(m, n - a))]
            k += 60.0 / bpm
    if 'passos' in s['sfx']:
        # (21/11) passos no ritmo da ação de cada cena (correndo ~2,9 por segundo, andando ~1,8); ruído curto e grave, pé esquerdo/direito
        from . import acao as AC
        for ini, cena in zip(inicios, plano['cenas']):
            at = cena.get('ator') or {}
            cad = AC.cadencia(at.get('acao'))
            if not cad:
                continue
            m = int(0.07 * sr)
            tt = np.arange(m) / sr
            k, lado = ini + 0.05, 0
            while k < ini + cena['duracao'] - 0.05:
                ruido = r.normal(0, 1, m).astype(np.float32)
                ruido = np.convolve(ruido, np.ones(14) / 14, mode='same')          # grave: passa-baixa
                pe = (ruido * np.exp(-tt * 55) + 0.6 * np.sin(2 * math.pi * (70 + 15 * lado) * tt) * np.exp(-tt * 40)) * (0.32 + 0.06 * lado)
                a = pos(k)
                x[a:a + m] += pe[:max(0, min(m, n - a))].astype(np.float32)
                k += 1.0 / cad * (1 + r.uniform(-0.04, 0.04))
                lado = 1 - lado
    if s.get('receita'):
        # (25/11) som novo montado pela receita medida no site: volume no tempo, timbre e batidas nos mesmos lugares
        from . import som_receita
        y = som_receita.sintetizar(s['receita'], duracao, sr, leito=s.get('leito', 1.0), batidas=s.get('batidas_peso', 1.0))
        x[:len(y)] += y[:n]
    if 'zumbido' in s['sfx']:
        x += (0.04 * np.sin(2 * math.pi * 60 * t) + 0.02 * np.sin(2 * math.pi * 120 * t)).astype(np.float32)
    if 'ambiente' in s['sfx']:
        marrom = np.cumsum(r.normal(0, 1, n)).astype(np.float32)
        marrom -= np.convolve(marrom, np.ones(4410) / 4410, mode='same')
        x += marrom / (np.abs(marrom).max() + 1e-6) * 0.06
    pico = np.abs(x).max()
    if pico > 0.95:
        x *= 0.95 / pico
    with wave.open(caminho, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return pico > 0


# ------------------------------------------------------------------ codificação híbrida
_NVENC = None


def nvenc_ok():
    global _NVENC
    if os.environ.get('VIDA_GPU', '1') == '0':
        return False
    if _NVENC is None:
        try:
            r = subprocess.run([ffmpeg(), '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=256x256:d=0.2', '-c:v', 'h264_nvenc', '-f', 'null', '-'],
                               capture_output=True, timeout=30, creationflags=SEM_JANELA)
            _NVENC = r.returncode == 0
        except Exception:
            _NVENC = False
    return _NVENC


def _abrir_ffmpeg(L, A, fps, saida, usar_gpu, qualidade):
    cod = ['-c:v', 'h264_nvenc', '-preset', 'p5', '-cq', '21' if qualidade == 'final' else '27'] if usar_gpu else \
          ['-c:v', 'libx264', '-preset', 'medium' if qualidade == 'final' else 'veryfast', '-crf', '19' if qualidade == 'final' else '26']
    cmd = [ffmpeg(), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{L}x{A}', '-r', str(fps), '-i', '-',
           *cod, '-pix_fmt', 'yuv420p', '-movflags', '+faststart', saida]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=SEM_JANELA)


def renderizar(plano, saida, pastas_permitidas=(), progresso=None, cancelar=None):
    """plano já validado ou cru. Escreve saida (.mp4). Devolve um relatório do que foi feito."""
    t0 = time.time()
    p = validar(plano, pastas_permitidas)
    L, A, fps = p['formato']['largura'], p['formato']['altura'], p['formato']['fps']
    if p['qualidade'] == 'previa' and max(L, A) > 854:          # prévia leve: 480p
        e = 854 / max(L, A)
        L, A = max(64, int(L * e) // 2 * 2), max(64, int(A * e) // 2 * 2)
    cenas = p['cenas']
    inicios, acc = [], 0.0
    for c in cenas:
        inicios.append(acc)
        acc += c['duracao']
    dur = acc
    if p.get('ventilador'):
        from . import ventilador as V
        primeira = next((c['cenario'] for c in cenas if c.get('cenario')), None)
        if primeira:
            vv = _vent(primeira)
            nos = V.agenda(vv, p['ventilador']['trocas'] or inicios[1:], p['ventilador']['t_clique'], dur, p['ventilador']['angulo_figura'])
            for c, ini in zip(cenas, inicios):
                if c.get('cenario'):
                    c['_vent'] = {'nos': nos, 'borrao': p['ventilador']['borrao']}
                    c['_inicio'] = ini
    nq = max(1, int(round(dur * fps)))
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    mudo = saida + '.mudo.mp4'
    usar_gpu = nvenc_ok()
    cache = {}

    def cena(i):
        if i not in cache:
            for k in list(cache):
                if k < i - 1:
                    del cache[k]                         # só 2-3 cenas na memória
            cache[i] = Cena(cenas[i], L, A, i)
        return cache[i]

    proc = _abrir_ffmpeg(L, A, fps, mudo, usar_gpu, p['qualidade'])
    escritos = 0
    try:
        for qi in range(nq):
            if cancelar and cancelar():
                raise InterruptedError('cancelado')
            t = qi / fps
            i = max(0, min(len(cenas) - 1, int(np.searchsorted(inicios, t, side='right') - 1)))
            c = cenas[i]
            lt = (t - inicios[i]) / c['duracao']
            q = cena(i).quadro(lt)
            # transição de entrada desta cena (centrada no início dela)
            if i > 0 and c['transicao'] != 'corte' and c['trans_dur'] > 0 and t - inicios[i] < c['trans_dur'] / 2:
                ant = cena(i - 1).quadro(min(1.0, (t - inicios[i - 1]) / cenas[i - 1]['duracao']))
                pp = 0.5 + (t - inicios[i]) / c['trans_dur']
                q = transicao(c['transicao'], ant, q, pp, i)
            elif i + 1 < len(cenas) and cenas[i + 1]['transicao'] != 'corte' and inicios[i + 1] - t < cenas[i + 1]['trans_dur'] / 2:
                prox = cena(i + 1).quadro(0.0)
                pp = 0.5 - (inicios[i + 1] - t) / cenas[i + 1]['trans_dur']
                q = transicao(cenas[i + 1]['transicao'], q, prox, pp, i + 1)
            if c['texto']:
                ent = min(1.0, (t - inicios[i]) / 0.35)
                sai = min(1.0, (inicios[i] + c['duracao'] - t) / 0.35)
                q = escrever(q, c['texto'], c['texto_pos'], max(0.0, min(ent, sai)))
            try:
                proc.stdin.write(np.ascontiguousarray(q).tobytes())
            except (BrokenPipeError, OSError):
                break
            escritos += 1
            if progresso and qi % 12 == 0:
                progresso(qi / nq)
        try:
            proc.stdin.close()
        except OSError:
            pass
        err = proc.stderr.read().decode('utf-8', 'replace')
        rc = proc.wait(timeout=300)
    except BaseException:
        try:
            proc.kill()
        except Exception:
            pass
        for f in (mudo,):
            try:
                os.remove(f)
            except OSError:
                pass
        raise
    if rc != 0 or escritos < nq:
        if usar_gpu:                                   # placa ocupada ou sem memória: cai para o processador e refaz
            global _NVENC
            _NVENC = False
            try:
                os.remove(mudo)
            except OSError:
                pass
            r = renderizar(plano, saida, pastas_permitidas, progresso, cancelar)
            r['aviso'] = 'a placa de vídeo falhou nesta vez; o vídeo foi feito no processador. Detalhe: ' + err[-200:]
            return r
        raise RuntimeError('o ffmpeg falhou: ' + err[-300:])
    wav = saida + '.som.wav'
    tem_som = sintetizar_som(p, inicios, dur, wav) if (p['som']['sfx'] or p['som']['bpm'] or p['som'].get('receita')) else False
    entradas = ['-i', mudo]
    mapa = ['-map', '0:v']
    filtro = []
    idx = 1
    if tem_som:
        entradas += ['-i', wav]
        idx_sfx = idx
        idx += 1
    if p['som']['musica']:
        entradas += ['-i', p['som']['musica']]
        idx_mus = idx
        idx += 1
    if tem_som and p['som']['musica']:
        filtro = ['-filter_complex', f'[{idx_mus}:a]volume={p["som"]["volume"]:.2f}[m];[{idx_sfx}:a][m]amix=inputs=2:duration=first[a]', '-map', '[a]']
    elif tem_som:
        mapa += ['-map', f'{idx_sfx}:a']
    elif p['som']['musica']:
        filtro = ['-filter_complex', f'[{idx_mus}:a]volume={p["som"]["volume"]:.2f}[a]', '-map', '[a]']
    if len(entradas) > 2:
        cmd = [ffmpeg(), '-v', 'error', '-y', *entradas, *mapa, *filtro, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-t', f'{dur:.3f}', saida]
        r = subprocess.run(cmd, capture_output=True, timeout=600, creationflags=SEM_JANELA)
        if r.returncode != 0:
            os.replace(mudo, saida)
        else:
            os.remove(mudo)
    else:
        os.replace(mudo, saida)
    try:
        os.remove(wav)
    except OSError:
        pass
    if progresso:
        progresso(1.0)
    return {'saida': saida, 'largura': L, 'altura': A, 'fps': fps, 'duracao_s': round(dur, 3), 'quadros': nq,
            'cenas': len(cenas), 'placa_de_video': usar_gpu, 'som': bool(tem_som or p['som']['musica']),
            'segundos': round(time.time() - t0, 2), 'qualidade': p['qualidade']}
