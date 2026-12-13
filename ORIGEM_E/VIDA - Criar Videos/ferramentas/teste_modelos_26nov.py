# -*- coding: utf-8 -*-
"""Teste do movimento de verdade no VID&A (Claude, 26/11/2026, decisão do doug).
3 pedidos pelo caminho real do programa (gerador.fazer: grafo primeiro, Wan2.2 de reserva), cada um gravado no vida.gep.sqlite
e como saída numerada (aparece em Exportar e fila e em Avaliar):
  1. "uma criança correndo" (texto -> vídeo)
  2. "um girassol balançando ao vento" (texto -> vídeo)
  3. foto animada (teste_look_1.png, importados)
Roda pelo executor (ficha vida_modelos_teste_26nov) com a vaga pesada pega pelo executor: este script NÃO mexe na trava.
Retoma sozinho: o que já tem resultado não roda de novo. Grava o resumo em saidas\\26nov_modelos\\resultado.json e FIM.txt."""
import datetime as dt
import json
import os
import sys
import time
import traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import gerador, grafo, motor  # noqa: E402

DADOS = r'E:\PROJETOS NERAEL\10 - VID&A (videos)'
SAIDAS = os.path.join(DADOS, 'saidas')
PASTA = os.path.join(SAIDAS, '26nov_modelos')
RES = os.path.join(PASTA, 'resultado.json')
PERMITIDAS = [os.path.join(DADOS, p) for p in ('importados', 'saidas', 'projetos', 'medicoes')]
TESTES = [
    {'id': 'crianca', 'pedido': 'uma criança correndo', 'imagem': None},
    {'id': 'girassol', 'pedido': 'um girassol balançando ao vento', 'imagem': None},
    {'id': 'foto', 'pedido': 'a mulher desta foto ganha vida: sorri, vira o rosto devagar para o lado e o casaco de pele mexe de leve',
     'imagem': os.path.join(DADOS, 'importados', 'teste_look_1.png')},
]
# 27/11: na 1ª foto o modelo tratou o manequim como estátua (quase não mexeu: 0,5 % da imagem). 2ª tentativa com o movimento
# dito com todas as letras e guia um pouco maior. Roda só com --so foto2.
EXTRA = {'foto2': {'id': 'foto2', 'imagem': os.path.join(DADOS, 'importados', 'teste_look_1.png'), 'regs': {'guia': 6.0},
                   'pedido': 'o manequim ganha vida e vira uma mulher de verdade: ela dá um passo à frente, levanta a mão direita, '
                             'vira o corpo devagar e o casaco de pele balança'}}


def ler():
    try:
        with open(RES, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'itens': {}}


def gravar(r):
    tmp = RES + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RES)


def proximo_numero():
    import re
    nums = [int(m.group(1)) for f in os.listdir(SAIDAS) for m in [re.match(r'^(\d{4})_', f)] if m]
    return (max(nums) + 1) if nums else 1


def main():
    os.makedirs(PASTA, exist_ok=True)
    r = ler()
    G = grafo.Grafo()
    if not G.ok:
        print('GRAFO INDISPONIVEL', G.erro, flush=True)
        return 2
    falhas = 0
    so = sys.argv[sys.argv.index('--so') + 1] if '--so' in sys.argv else None
    for t in ([EXTRA[so]] if so else TESTES):
        if r['itens'].get(t['id'], {}).get('arquivo') and os.path.exists(r['itens'][t['id']]['arquivo']):
            print('já feito:', t['id'], flush=True)
            continue
        n = proximo_numero()
        base = os.path.join(SAIDAS, f"{n:04d}_modelo_{t['id']}_{dt.datetime.now().strftime('%d%b_%H%M').lower()}")
        print(f'== {t["id"]}: {t["pedido"]} -> {base}', flush=True)
        t0 = time.time()
        try:
            ficha = gerador.fazer(G, t['pedido'], base, imagem=t['imagem'], regs=t.get('regs'), prog=lambda x: None,
                                  renderizar=motor.renderizar, permitidas=PERMITIDAS)
            rg = ficha.get('regulagens') or {}
            ficha['numero'] = n
            ficha['relatorio'] = {'largura': rg.get('largura'), 'altura': rg.get('altura'), 'fps': rg.get('fps'),
                                  'duracao_s': round(rg.get('quadros', 0) / max(1, rg.get('fps', 24)), 2), 'qualidade': 'final',
                                  'placa_de_video': True, 'segundos': (ficha.get('motor') or {}).get('total_s'), 'som': False,
                                  'aviso': (ficha.get('decisao') or {}).get('motivo')}
            with open(base + '.json', 'w', encoding='utf-8') as f:
                json.dump(ficha, f, ensure_ascii=False, indent=1)
            r['itens'][t['id']] = {'numero': n, 'pedido': t['pedido'], 'arquivo': ficha['arquivo'], 'minutos': round((time.time() - t0) / 60, 1),
                                   'episodio_gep': ficha.get('episodio_gep'), 'decisao': ficha.get('decisao'), 'prompt_en': ficha.get('prompt_en'),
                                   'motor': {k: v for k, v in (ficha.get('motor') or {}).items() if k != 'pose'}, 'pose': ficha.get('pose'),
                                   'movimento': ficha.get('movimento'), 'sombra': ficha.get('sombra'), 'imagem': t['imagem']}
            print('OK', t['id'], json.dumps(r['itens'][t['id']]['motor'], ensure_ascii=False), flush=True)
        except Exception as ex:
            falhas += 1
            r['itens'].setdefault(t['id'], {})['erro'] = traceback.format_exc()[-1500:]
            print('ERRO', t['id'], repr(ex), flush=True)
        gravar(r)
    G.fechar()
    if falhas:
        return 1
    with open(os.path.join(PASTA, f'FIM_{so}.txt' if so else 'FIM.txt'), 'w', encoding='utf-8') as f:
        f.write('terminou ' + dt.datetime.now().isoformat())
    print('TERMINOU', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
