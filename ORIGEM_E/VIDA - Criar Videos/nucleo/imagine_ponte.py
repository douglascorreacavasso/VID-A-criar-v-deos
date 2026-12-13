# -*- coding: utf-8 -*-
"""Ponte VID&A -> IMAGINE (Claude, 21/11/2026; infraestrutura). Pedido do doug: no "do zero" sem foto o VID&A só fazia fundos de
cor; "criança correndo" não tinha criança. Aqui o VID&A pede ao IMAGINE (outro programa do doug, banco de 119 conceitos):
  - o CENÁRIO do pedido sem os objetos (céu/chão, campo, praia...),
  - o ATOR: o recorte do conceito pedido (criança, cachorro...), escolhendo o exemplar mais "de corpo inteiro" (mais alto que largo).
Roda o IMAGINE em outro processo (os dois programas têm uma pasta 'nucleo' e não podem se misturar no mesmo Python).
"""
import json
import os
import subprocess
import sys

IMAGINE = os.environ.get('IMAGINE_PASTA', r'C:\Users\Douglas\Downloads\IMAGINE - Criar Imagens')

_SCRIPT = r'''
import sys, os, json, glob
import numpy as np, cv2
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.join(os.getcwd(), 'nucleo'))
from nucleo import motor as MO, gerador as G, entender as EN, banco as B
pedido, pasta, W, H, semente = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
m = MO.Motor()
idx, tipos = m.conceitos_conhecidos()
cena = EN.entender(pedido, tipos)
rnd = np.random.RandomState(semente)
objs = list(cena.get('objetos') or [])
fundo_cena = dict(cena); fundo_cena['objetos'] = []
r = G.criar(fundo_cena, m._escolhedor(idx, rnd, set()), W, H, rnd)
os.makedirs(pasta, exist_ok=True)
cen_arq = os.path.join(pasta, 'cenario.png')
cv2.imwrite(cen_arq, cv2.cvtColor(r['img'], cv2.COLOR_RGB2BGR))
out = {'cenario': cen_arq, 'horizonte': r.get('horizonte'), 'conceitos': [o['conceito'] for o in objs],
       'corrigidas': cena.get('corrigidas') or {}, 'ator': None, 'falta': []}
PESSOAS = {'crianca', 'menino', 'menina', 'bebe', 'homem', 'mulher', 'pessoa', 'princesa', 'guerreiro', 'mago', 'bruxa', 'cavaleiro',
           'astronauta'}
for o in objs[:1]:
    arqs = idx.get(o['conceito']) or []
    melhor, nota = None, -1
    for a in arqs:
        try:
            d = B.ler_modelo(a)
        except Exception:
            continue
        if d['reg'].get('tipo') != 'objeto' or d.get('alfa') is None or 'caixa_obj' not in d['reg']:
            continue
        x, y, bw, bh = d['reg']['caixa_obj']
        al = (d['alfa'][y:y + bh, x:x + bw] > 0.5).astype(np.uint8)
        cheio = float(al.mean())                                               # recorte inteiro, sem buracos
        nc, cc, st, _ = cv2.connectedComponentsWithStats(al, 8)
        um_so = float(st[1:, 4].max()) / max(1.0, float(st[1:, 4].sum())) if nc > 1 else 0.0
        # corpo inteiro = mais alto que largo, UM pedaço só (duas cabeças empilhadas não contam como corpo)
        n_ = min(3.0, bh / max(1.0, bw)) * (0.5 + cheio) * um_so ** 3
        if o['conceito'] in PESSOAS:          # gente: rosto grande sem roupa = retrato de busto, não corpo (pele demais)
            im_, al_ = G.objeto_de_modelo(d, 160, False)
            hsv = cv2.cvtColor(im_, cv2.COLOR_RGB2HSV)
            pele = float(((hsv[..., 0] < 25) & (hsv[..., 1] > 40) & (hsv[..., 1] < 170) & (hsv[..., 2] > 90))[al_ > 0.5].mean())
            n_ *= max(0.05, 1.0 - pele)
        if n_ > nota:
            melhor, nota = d, n_
    if melhor is None:
        out['falta'].append(o['conceito'])
        continue
    img, alfa = G.objeto_de_modelo(melhor, int(H * 0.5), False, o.get('cor'))
    rgba = np.dstack([img, (np.clip(alfa, 0, 1) * 255).astype(np.uint8)])
    ator = os.path.join(pasta, 'ator.png')
    cv2.imwrite(ator, cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    x, y, bw, bh = melhor['reg']['caixa_obj']
    out['ator'] = {'arquivo': ator, 'conceito': o['conceito'], 'proporcao_altura_largura': round(bh / max(1, bw), 2),
                   'fonte': melhor['reg'].get('fonte')}
print('@@' + json.dumps(out, ensure_ascii=False))
'''


def preparar(pedido, pasta, largura=720, altura=1280, semente=7, tempo=120):
    """Volta dict(cenario, ator{arquivo, conceito}, conceitos, falta) ou {'erro': ...}."""
    py = sys.executable.replace('pythonw.exe', 'python.exe')
    try:
        r = subprocess.run([py, '-c', _SCRIPT, pedido, pasta, str(int(largura)), str(int(altura)), str(int(semente))], cwd=IMAGINE,
                           capture_output=True, timeout=tempo, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception as ex:
        return {'erro': f'IMAGINE não respondeu: {ex}'}
    sai = r.stdout.decode('utf-8', 'replace')
    linha = next((x for x in sai.splitlines() if x.startswith('@@')), None)
    if not linha:
        return {'erro': 'IMAGINE falhou: ' + r.stderr.decode('utf-8', 'replace')[-400:]}
    return json.loads(linha[2:])
