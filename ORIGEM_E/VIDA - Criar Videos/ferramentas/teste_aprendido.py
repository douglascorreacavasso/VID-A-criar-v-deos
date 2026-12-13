# -*- coding: utf-8 -*-
"""TESTE MEDIDO do uso do aprendido no laço de réplica (Claude, 25/11/2026, infraestrutura).

Pedido do doug (20/11): segurar o laço e o corpus e "religar só depois de provar que melhora".
Braço A = como era (receita de fábrica + mudanças ao acaso). Braço B = com o aprendido (receitas de vídeos parecidos +
regras de conserto), DEIXANDO O PRÓPRIO VÍDEO DE FORA do conhecimento (senão seria colar a resposta).
Mesmos 21 vídeos, mesma semente por vídeo, mesmo número de tentativas (CICLOS), mesma banca.
Retoma de onde parou (cada braço guarda estado por vídeo). No fim grava o relatório e FIM.txt.
"""
import json
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
NOME = 'ab25nov'
CICLOS = 16
PASTA = r'E:\PROJETOS\VID&A – criar  vídeos\laco_vida'
PARAR = os.path.join(PASTA, 'PARAR_TESTE.txt')
FIM = os.path.join(PASTA, f'TESTE_{NOME}_FIM.txt')
REL = r'C:\Users\Douglas\Downloads\RELATORIOS_SAIDA_CLAUDE_douglas.cavasso\16NOV_vida_criar_videos\TESTE_USO_DO_APRENDIDO_25NOV.md'


def ler(braco):
    out = {}
    for d in sorted(os.listdir(PASTA)):
        est = os.path.join(PASTA, d, f'teste_{NOME}_{braco}', 'estado.json')
        if os.path.exists(est):
            e = json.load(open(est, encoding='utf-8'))
            hist = []
            try:
                hist = [json.loads(l) for l in open(os.path.join(os.path.dirname(est), 'historico.jsonl'), encoding='utf-8')]
            except Exception:
                pass
            if e.get('melhor') and e.get('ciclos', 0) >= CICLOS:
                curva, m = [], 0
                for l in hist[:CICLOS]:
                    m = max(m, l.get('nota') or 0)
                    curva.append(m)
                ganhos = {}
                for l in hist[:CICLOS]:
                    if l.get('subiu'):
                        o = (l.get('origem') or 'base').split(' (')[0].split(' ')[0]
                        ganhos[o] = ganhos.get(o, 0) + 1
                out[d] = {'nota': e['melhor']['nota'], 'curva': curva, 'pior': (e['melhor'].get('criticas') or [{}])[0].get('critico'),
                          'subidas_por_origem': ganhos}
    return out


def relatorio():
    a, b = ler('A'), ler('B')
    ids = sorted(set(a) & set(b))
    if not ids:
        return None
    da = [a[i]['nota'] for i in ids]
    db = [b[i]['nota'] for i in ids]
    melhor = sum(y > x + 1e-4 for x, y in zip(da, db))
    pior = sum(y < x - 1e-4 for x, y in zip(da, db))
    media_a, media_b = sum(da) / len(ids), sum(db) / len(ids)
    import statistics
    difs = [y - x for x, y in zip(da, db)]
    desvio = statistics.pstdev(difs) if len(difs) > 1 else 0
    # quantas tentativas o B precisou para chegar na nota final do A
    alcance = []
    for i in ids:
        alvo = a[i]['nota']
        k = next((n + 1 for n, v in enumerate(b[i]['curva']) if v >= alvo - 1e-4), None)
        alcance.append(k)
    passou = media_b > media_a + 0.005 and melhor > pior
    L = ['# Teste medido: o laço do VID&A usando o que aprendeu', '',
         f'*Feito pelo programa (laco_vida.py --teste {NOME}), montado pelo Claude em 25/11/2026. Relatório gerado em {time.strftime("%d/%m/%Y %H:%M")}.*', '',
         '## Como foi feito', '',
         f'- {len(ids)} vídeos do PixVerse, {CICLOS} tentativas por vídeo em cada braço, mesma semente, mesma banca de críticos.',
         '- **A (como era):** começa da receita de fábrica e muda parâmetros ao acaso.',
         '- **B (com o aprendido):** começa pelas receitas de vídeos parecidos e mexe primeiro no parâmetro que já consertou o pior crítico. '
         'O conhecimento do próprio vídeo testado fica de fora (senão seria colar a resposta).', '',
         '## Resultado', '',
         f'- Nota média da melhor réplica: **A {media_a:.3f}** x **B {media_b:.3f}** (diferença {media_b - media_a:+.3f}, desvio {desvio:.3f}).',
         f'- B ficou melhor em **{melhor}** vídeos, pior em **{pior}**, empatou em {len(ids) - melhor - pior}.',
         f'- B alcançou a nota final do A em média com {sum(k for k in alcance if k) / max(1, sum(1 for k in alcance if k)):.1f} tentativas '
         f'(alcançou em {sum(1 for k in alcance if k)} de {len(ids)}).',
         f'- Veredito: **{"MELHOROU, pode religar o laço" if passou else "NÃO MELHOROU o suficiente, laço continua segurado"}** '
         '(regra: média maior que A + 0,005 e mais vídeos melhores que piores).', '',
         '## Vídeo a vídeo', '', '| vídeo | A | B | diferença | pior crítico em B | subidas em B por origem |', '|---|---|---|---|---|---|']
    for i in ids:
        L.append(f'| {i} | {a[i]["nota"]:.3f} | {b[i]["nota"]:.3f} | {b[i]["nota"] - a[i]["nota"]:+.3f} | {b[i]["pior"]} | '
                 f'{", ".join(f"{k} {v}" for k, v in b[i]["subidas_por_origem"].items())} |')
    L += ['', 'Limite honesto: a meta do laço é 0,90 e as notas ficam perto de 0,5; o aprendido acelera e ajusta a receita '
          '(tempo, câmera, transição, cor, som), mas não inventa o corpo da pessoa se mexendo. Isso continua sendo o limite do VID&A sem modelo gerador.']
    os.makedirs(os.path.dirname(REL), exist_ok=True)
    open(REL, 'w', encoding='utf-8').write('\n'.join(L))
    res = {'media_A': round(media_a, 4), 'media_B': round(media_b, 4), 'melhor': melhor, 'pior': pior, 'n': len(ids), 'passou': passou}
    json.dump(res, open(os.path.join(PASTA, f'TESTE_{NOME}_RESULTADO.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return res


def main():
    for braco in ('A', 'B'):
        if os.path.exists(PARAR):
            print('PARAR_TESTE.txt: parei com calma', flush=True)
            return
        r = subprocess.run([PY, '-X', 'utf8', os.path.join(AQUI, 'laco_vida.py'), '--ciclos', str(CICLOS), '--teste', NOME, '--braco', braco],
                           cwd=AQUI)
        print(f'braço {braco} terminou com código {r.returncode}', flush=True)
        if os.path.exists(os.path.join(PASTA, 'PARAR.txt')) or os.path.exists(PARAR):
            return
    res = relatorio()
    print('RESULTADO', res, flush=True)
    if res and res['n'] >= 18:
        open(FIM, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False))


if __name__ == '__main__':
    main()
