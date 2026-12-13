# -*- coding: utf-8 -*-
"""Galeria HTML numerada do VID&A (Claude, 16/11/2026).
1) fotografa as telas do programa no ar (Edge sem janela) · 2) o corpus estudado · 3) os vídeos criados · 4) os testes.
Uso: python galeria.py   (o servidor do VID&A precisa estar no ar na 8784 para as fotos das telas)"""
import html
import json
import os
import subprocess
import sys
import time
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import corpus  # noqa: E402

REL = r'C:\Users\Douglas\Downloads\RELATORIOS_SAIDA_CLAUDE_douglas.cavasso\16NOV_vida_criar_videos'
IMGS = os.path.join(REL, 'galeria_telas')
SAIDAS = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\saidas'
EDGE = next((e for e in (r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe') if os.path.exists(e)), None)
TELAS = [('inicio', 'Início · pedido do zero e os 3 modos'), ('importar', 'Importar fotos, vídeos e sons'), ('editar', 'Editar · plano antes de rodar e cenas'),
         ('efeitos', 'Efeitos e cor'), ('animar', 'Animar fotos (6 receitas prontas)'), ('replicar&corpus=429772853232195', 'Replicar · o vídeo do ventilador estudado'),
         ('replicar&corpus=434884625669242', 'Replicar · Vice City (7 trechos)'), ('receita', 'Receita do vídeo atual'), ('avaliar', 'Avaliar às cegas'),
         ('exportar', 'Exportar e fila'), ('resultado', 'Resultado'), ('grafo', 'Grafo GEP do VID&A'), ('config', 'Configurações'), ('ajuda', 'Ajuda · modo instrução')]
uri = lambda p: 'file:///' + p.replace('\\', '/').replace(' ', '%20').replace('#', '%23').replace('&', '%26')
e = html.escape


def fotografar():
    os.makedirs(IMGS, exist_ok=True)
    feitas = []
    if not EDGE:
        return feitas
    try:
        urllib.request.urlopen('http://127.0.0.1:8784/api/estado', timeout=5).read()
    except Exception:
        print('servidor fora do ar: sem fotos das telas')
        return feitas
    perfil = os.path.join(os.environ.get('TEMP', REL), 'vida_galeria_edge')
    for i, (t, nome) in enumerate(TELAS, 1):
        arq = os.path.join(IMGS, f'{i:02d}_{t.split("&")[0]}.png')
        subprocess.run([EDGE, '--headless=new', '--disable-gpu', f'--user-data-dir={perfil}', '--hide-scrollbars', '--window-size=1440,900',
                        '--virtual-time-budget=6000', f'--screenshot={arq}', f'http://127.0.0.1:8784/#tela={t}'], capture_output=True, timeout=90)
        if os.path.exists(arq):
            feitas.append((i, nome, arq))
    return feitas


def main():
    telas = fotografar()
    partes = ['<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>VID&amp;A · galeria numerada</title><style>',
              'body{font-family:Segoe UI,sans-serif;background:#12070d;color:#f4e9ee;margin:0;padding:24px}h1{margin:0 0 4px}h2{border-bottom:1px solid #5a2a3c;padding-bottom:6px;margin-top:34px}',
              '.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:16px}.c{background:#22101a;border:1px solid #4a2232;border-radius:12px;padding:10px}',
              '.c img,.c video{width:100%;border-radius:8px;background:#000}.n{display:inline-block;background:#f43f5e;color:#fff;font-weight:700;border-radius:6px;padding:1px 8px;margin-right:6px}',
              '.p{font-size:12.5px;color:#d9c3cc;line-height:1.45}.m{display:flex;gap:4px;overflow-x:auto}.m img{width:64px;height:110px;object-fit:cover;border-radius:5px}.sub{color:#b9a1ab}',
              'table{border-collapse:collapse;font-size:13px}td,th{border-bottom:1px solid #4a2232;padding:5px 8px;text-align:left}</style></head><body>',
              f'<h1>VID&amp;A · galeria numerada</h1><div class="sub">Gerada em {time.strftime("%d/%m/%Y %H:%M")} pelo Claude. Programa fora do Nerael; aprende no grafo E:\\NERAEL_GEP\\vida.gep.sqlite.</div>']
    n = 0
    partes.append('<h2>1. Telas do programa (fotografadas com o programa no ar)</h2><div class="g">')
    for i, nome, arq in telas:
        n += 1
        partes.append(f'<div class="c"><span class="n">{n}</span><b>{e(nome)}</b><a href="{uri(arq)}"><img src="{uri(arq)}"></a></div>')
    partes.append('</div><h2>2. Corpus do PixVerse estudado (pedido x resultado medido)</h2><div class="g">')
    for it in corpus.listar():
        n += 1
        d = os.path.join(corpus.CORPUS, it['id'])
        r = it.get('resumo') or {}
        cenas = sorted(f for f in os.listdir(os.path.join(d, 'estudo')) if f.startswith('cena_')) if os.path.isdir(os.path.join(d, 'estudo')) else []
        nota = r.get('nota_tempo')
        partes.append(f'<div class="c"><span class="n">{n}</span><b>{e(it["titulo"])}</b> <span class="sub">{e(it["modo"])} · {e(it["modelo"])}</span>'
                      f'<video src="{uri(os.path.join(d, "resultado.mp4"))}" controls preload="none" poster="{uri(os.path.join(d, it["primeiro"])) if it["primeiro"] else ""}"></video>'
                      f'<div class="m">{"".join(f"<img src={chr(34)}{uri(os.path.join(d, chr(101) + "studo", c))}{chr(34)}>" for c in cenas[:12])}</div>'
                      f'<div class="p">{e((r.get("pedido_resumo") or "")[:420])}<br><b>Medido:</b> {e(str((r.get("medido") or {}).get("duracao_s")))} s, {e(str((r.get("medido") or {}).get("cortes")))} cortes, trocas escondidas {e(str((r.get("medido") or {}).get("trocas_escondidas_s")))}'
                      f'<br><b>Fidelidade ao tempo pedido:</b> {"sem marcas de tempo no pedido" if nota is None else str(round(nota * 100)) + "%"} · receita de {r.get("pecas")} peças</div></div>')
    partes.append('</div><h2>3. Vídeos criados pelo VID&amp;A (saídas numeradas)</h2><div class="g">')
    for f in sorted(os.listdir(SAIDAS)) if os.path.isdir(SAIDAS) else []:
        if not f.endswith('.json'):
            continue
        j = json.load(open(os.path.join(SAIDAS, f), encoding='utf-8'))
        n += 1
        rel = j.get('relatorio', {})
        cams = ' → '.join(c.get('camera', '') for c in j.get('plano', {}).get('cenas', []))
        partes.append(f'<div class="c"><span class="n">{n}</span><b>Saída {j["numero"]} · {e(j.get("modo") or "")}</b> <span class="sub">{e(j.get("referencia") or "")}</span>'
                      f'<video src="{uri(j["arquivo"])}" controls preload="none"></video><div class="p">{rel.get("largura")}×{rel.get("altura")} · {rel.get("duracao_s")} s · '
                      f'{"placa de vídeo" if rel.get("placa_de_video") else "processador"} · {rel.get("segundos")} s para fazer<br>câmeras: {e(cams)}<br>nota: {e(str(j.get("nota")))} {e(", ".join(j.get("defeitos") or []))}</div></div>')
    partes.append('</div><h2>4. Testes</h2>')
    for nome, arq in (('Bancada de ataque', os.path.join(RAIZ, 'testes', 'resultado_bancada_ataque.json')), ('Estresse (~200 cenários)', os.path.join(RAIZ, 'testes', 'resultado_estresse_200.json'))):
        if os.path.exists(arq):
            t = json.load(open(arq, encoding='utf-8'))
            falhas = [c for c in t['casos'] if not c['passou']]
            partes.append(f'<h3>{e(nome)}: {t["passaram"]}/{t["total"]} passaram ({e(t["quando"])})</h3>')
            if falhas:
                partes.append('<table><tr><th>falhou</th><th>detalhe</th></tr>' + ''.join(f'<tr><td>{e(c.get("ataque") or c.get("cenario"))}</td><td>{e(c["detalhe"])}</td></tr>' for c in falhas) + '</table>')
    partes.append('</body></html>')
    destino = os.path.join(REL, 'GALERIA_VIDA.html')
    open(destino, 'w', encoding='utf-8').write('\n'.join(partes))
    print('galeria:', destino, n, 'itens')


if __name__ == '__main__':
    main()
