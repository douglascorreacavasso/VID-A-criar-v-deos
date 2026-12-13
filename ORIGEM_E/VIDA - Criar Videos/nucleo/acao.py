# -*- coding: utf-8 -*-
"""AÇÃO do pedido (Claude, 21/11/2026; infraestrutura). Pedido do doug: "pedi uma criança correndo e ele só fez pulsos de cor".

1) ler(pedido): acha o verbo de movimento ("correndo", "andando", "pulando", "voando", "nadando", "dançando", "girando").
2) posicao(acao, t, ...): onde a figura está em cada instante (0..1 da cena): atravessa a tela, sobe e desce no ritmo do passo,
   inclina para a frente na corrida, dá o salto no pulo, ondula no voo. É um boneco recortado que se desloca (como animação
   de recorte): as pernas NÃO se mexem. Para perna de verdade, a técnica é o manequim (vídeo de alguém correndo vestido com a foto).
3) cadencia(acao): passos por segundo para o som de passos sintetizado.
Sem modelo: só trigonometria.
"""
import math
import re
import unicodedata

VERBOS = {
    'correndo': ('correndo', 'corre', 'correr', 'corrida', 'running', 'run'),
    'andando': ('andando', 'anda', 'andar', 'caminhando', 'caminha', 'caminhar', 'passeando', 'walking', 'walk'),
    'pulando': ('pulando', 'pula', 'pular', 'saltando', 'salta', 'pulos', 'jumping', 'jump'),
    'voando': ('voando', 'voa', 'voar', 'flying', 'fly'),
    'nadando': ('nadando', 'nada', 'nadar', 'swimming', 'swim'),
    'dancando': ('dancando', 'danca', 'dancar', 'dancing', 'dance'),
    'girando': ('girando', 'gira', 'rodopiando', 'spinning'),
}
CADENCIA = {'correndo': 2.9, 'andando': 1.8, 'pulando': 1.4, 'dancando': 2.0}


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def ler(pedido):
    t = ' ' + re.sub(r'[^a-z0-9 ]', ' ', _norm(pedido)) + ' '
    for k, formas in VERBOS.items():
        if any(' ' + f + ' ' in t for f in formas):
            return k
    return None


def cadencia(acao):
    return CADENCIA.get(acao, 0.0)


def posicao(acao, t, L, A, w, h, dur=3.0, da_esquerda=True):
    """t: 0..1 dentro da cena. Volta (cx, base_y, angulo_graus, esc_x, esc_y) em pixels da tela (base_y = pé da figura)."""
    seg = t * dur
    chao = A * 0.93
    ida = (lambda p: p) if da_esquerda else (lambda p: 1 - p)
    if acao == 'correndo':
        p = ida(t)
        cx = -0.35 * w + p * (L + 0.7 * w)
        fase = seg * CADENCIA['correndo'] * 2 * math.pi
        quica = abs(math.sin(fase)) * h * 0.07
        return cx, chao - quica, (-7.0 if da_esquerda else 7.0) + 2.5 * math.sin(fase), 1.0, 1.0 - 0.04 * math.cos(2 * fase)
    if acao == 'andando':
        p = ida(t)
        cx = L * 0.12 + p * L * 0.76
        fase = seg * CADENCIA['andando'] * 2 * math.pi
        return cx, chao - abs(math.sin(fase)) * h * 0.025, 1.5 * math.sin(fase), 1.0, 1.0
    if acao == 'pulando':
        fase = (seg * CADENCIA['pulando']) % 1.0
        alto = math.sin(math.pi * fase) * h * 0.45
        agacha = 1.0 - 0.12 * max(0.0, math.cos(math.pi * fase)) ** 8          # amassa ao tocar o chão
        return L * 0.5, chao - alto, 0.0, 1.0 + (1 - agacha) * 0.5, agacha
    if acao == 'voando':
        p = ida(t)
        cx = -0.3 * w + p * (L + 0.6 * w)
        return cx, A * 0.45 + math.sin(seg * 2.2) * A * 0.06 + h / 2, 8.0 * math.sin(seg * 2.2), 1.0, 1.0
    if acao == 'nadando':
        p = ida(t)
        cx = -0.3 * w + p * (L + 0.6 * w)
        return cx, A * 0.7 + math.sin(seg * 3.0) * A * 0.03, 80.0 if da_esquerda else -80.0, 1.0, 1.0
    if acao == 'dancando':
        fase = seg * 2 * math.pi * CADENCIA['dancando'] / 2
        return L * 0.5 + math.sin(fase) * L * 0.12, chao - abs(math.sin(2 * fase)) * h * 0.05, 12 * math.sin(fase), 1.0, 1.0
    if acao == 'girando':
        return L * 0.5, chao, 0.0, math.cos(seg * 2 * math.pi * 0.8), 1.0
    return L * 0.5, chao, 0.0, 1.0, 1.0
