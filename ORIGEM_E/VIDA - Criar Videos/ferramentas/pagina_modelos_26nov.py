# -*- coding: utf-8 -*-
"""Página curta para o doug avaliar os 3 testes do movimento de verdade (Claude, 26/11/2026).
Lê saidas\\26nov_modelos\\resultado.json e grava saidas\\26nov_modelos\\FEEDBACK_26NOV.html (o feedback padrão entra pelo
Feedbacks\\_montar\\padronizar.py)."""
import html
import json
import os

PASTA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\saidas\26nov_modelos'
R = json.load(open(os.path.join(PASTA, 'resultado.json'), encoding='utf-8'))
TIT = {'crianca': '1. "uma criança correndo" (texto → vídeo)', 'girassol': '2. "um girassol balançando ao vento" (texto → vídeo)',
       'foto': '3. Foto animada (teste_look_1.png): o modelo quase não mexeu, tratou o manequim como estátua',
       'foto2': '4. Mesma foto, 2ª tentativa: o movimento dito com todas as letras ("o manequim vira uma mulher de verdade, dá um passo...")'}
NOTA = {'foto': 'Medido: só 0,5 % da imagem se mexe. Por isso veio a 2ª tentativa logo abaixo (se ela já rodou).'}


def rel(p):
    return os.path.relpath(p, PASTA).replace('\\', '/') if p else ''


def n(x, d=1):
    return '—' if x is None else (f'{x:.{d}f}'.replace('.', ',') if isinstance(x, float) else str(x))


partes = []
for k in ('crianca', 'girassol', 'foto', 'foto2'):
    it = R['itens'].get(k) or {}
    if k == 'foto2' and not it:
        continue
    if not it.get('arquivo'):
        partes.append(f'<div class="item"><h2>{TIT[k]}</h2><p>Não saiu: {html.escape(str(it.get("erro", "não rodou"))[-300:])}</p></div>')
        continue
    m, mv, ps, sb = it.get('motor') or {}, it.get('movimento') or {}, it.get('pose') or {}, it.get('sombra') or {}
    lado = f'<figure><video src="{rel(it["arquivo"])}" controls loop muted autoplay playsinline></video><figcaption>Wan2.2 (modelo de fora)</figcaption></figure>'
    if it.get('imagem'):
        lado = (f'<figure><img src="{rel(it["imagem"])}"><figcaption>foto original</figcaption></figure>' + lado)
    if sb.get('arquivo'):
        lado += f'<figure><video src="{rel(sb["arquivo"])}" controls loop muted autoplay playsinline></video><figcaption>o grafo sozinho tentando (semelhança {n(sb.get("semelhanca"), 2)})</figcaption></figure>'
    pose = ''
    if ps.get('quadros_com_pessoa'):
        pose = f' · corpo achado em {ps["quadros_com_pessoa"]} de {ps.get("quadros_medidos")} quadros medidos' + \
               (f', passada {n(ps.get("passada_hz"), 2)} por segundo' if ps.get('passada_hz') else '')
    partes.append(f'''<div class="item"><h2>{TIT[k]}</h2><div class="lado">{lado}</div>
<p class="s">Saída nº {it["numero"]} · {n(m.get("total_s") and m["total_s"] / 60)} min na placa · memória da placa {n(m.get("vram_pico_gb"))} GB · {m.get("transformer", "")}
· movimento medido {n(mv.get("movimento_medio"), 2)}{pose}</p>
<p class="s">Frase que o modelo recebeu: {html.escape(it.get("prompt_en") or "")}</p>{('<p class="s">' + NOTA[k] + '</p>') if k in NOTA else ''}</div>''')

pagina = f'''<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>VID&amp;A 26/11: movimento de verdade (Wan2.2)</title><style>
:root{{--fundo:#f6f2ea;--cartao:#fffdf8;--texto:#2f2b26;--suave:#6d665d;--borda:#e2ddd2}}
@media (prefers-color-scheme:dark){{:root{{--fundo:#1f1d1a;--cartao:#2a2824;--texto:#ece7de;--suave:#b3ab9f;--borda:#3d3a35}}}}
body{{margin:0;padding:16px;background:var(--fundo);color:var(--texto);font:17px/1.5 system-ui,Segoe UI,sans-serif}}
h1{{font-size:22px;margin:0 0 6px}}p{{margin:6px 0}}.s{{color:var(--suave);font-size:15px}}
.item{{background:var(--cartao);border:1px solid var(--borda);border-radius:14px;padding:14px;margin:16px 0;max-width:1100px}}
.item h2{{font-size:18px;margin:0 0 8px}}.lado{{display:flex;gap:10px;flex-wrap:wrap}}.lado figure{{margin:0;flex:1 1 240px;max-width:420px}}
video,img{{width:100%;border-radius:10px;display:block}}figcaption{{font-size:14px;color:var(--suave);margin-top:4px}}</style></head><body>
<h1>VID&amp;A, 26/11: o pedido vira vídeo de verdade</h1>
<p>Feito pelo programa VID&amp;A (fora do Nerael), montado pelo Claude. O grafo do VID&amp;A ainda não sabe estes efeitos, então o modelo aberto
<b>Wan2.2</b> (licença Apache-2.0, no seu PC, sem nuvem) fez os vídeos. Cada um foi medido e gravado no grafo com o pedido, as regulagens e o movimento,
para o grafo aprender e um dia fazer sozinho. Sua nota aqui (e em Avaliar, no programa) é o que decide quando o grafo assume.</p>
<p class="s">2 segundos cada, 832×480 (ou do formato da foto), 30 passos. Dá para pedir 720p, mais lento.</p>
{"".join(partes)}
</body></html>'''
with open(os.path.join(PASTA, 'FEEDBACK_26NOV.html'), 'w', encoding='utf-8') as f:
    f.write(pagina)
print('ok', os.path.join(PASTA, 'FEEDBACK_26NOV.html'))
