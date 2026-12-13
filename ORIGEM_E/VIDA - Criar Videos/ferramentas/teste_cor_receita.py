# -*- coding: utf-8 -*-
"""Teste medido da COR PELA RECEITA (Claude, 26/11/2026): para cada vídeo, a melhor receita do braço B do teste A x B, com o
som pela receita ligado, renderizada sem a cor pela receita e com ela (força 0,5 e 0,9), e julgada pela mesma banca.
Uso: python teste_cor_receita.py [--max N]. Saída: laco_vida\\TESTE_cor_receita_26nov.json (+ _FIM.txt quando fizer todos)."""
import json
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
sys.path.insert(0, AQUI)
import laco_vida as lv  # noqa: E402
from nucleo import criticos, medir, motor  # noqa: E402

try:
    import paginacao
    paginacao.limitar(os.getpid(), 3)
except Exception:
    pass

SAIDA = os.path.join(lv.PASTA, 'TESTE_cor_receita_26nov.json')
TMP = os.path.join(lv.PASTA, '_teste_cor')
VARIANTES = (('sem_cor', False, 0.0), ('cor_0.5', True, 0.5), ('cor_0.9', True, 0.9))
OLHAR = ('paleta', 'cor (CIEDE2000 do CIS)', 'brilho', 'contraste', 'aparência (SSIM do CIS)')


def main():
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 99
    os.makedirs(TMP, exist_ok=True)
    feitos = json.load(open(SAIDA, encoding='utf-8')).get('itens', []) if os.path.exists(SAIDA) else []
    ja = {f['id'] for f in feitos}
    banca = criticos.banca_video()
    todos = [d for d in sorted(os.listdir(lv.PASTA)) if os.path.exists(os.path.join(lv.PASTA, d, 'teste_ab25nov_B', 'estado.json'))]
    for d in todos:
        if d in ja or len(feitos) >= mx:
            continue
        prep = lv.preparar(d)
        alvo = criticos.ler_video(prep['alvo'])
        ctx = {'trocas_alvo_s': prep['eventos'][:30], 'som_alvo': prep['som_alvo'], 'cortes_alvo': prep['cortes_alvo']}
        if prep['mov_do_alvo']:
            ctx['pesos_zero'] = ['movimento da figura', 'silhueta', 'posição da figura', 'tamanho da figura']
        banca.calibrar(alvo, ctx)
        p0 = dict(lv.BASE, **json.load(open(os.path.join(lv.PASTA, d, 'teste_ab25nov_B', 'estado.json'), encoding='utf-8'))['melhor_params'])
        p0.update(som_receita=True)
        linha = {'id': d}
        for nome, liga, forca in VARIANTES:
            p = dict(p0, cor_receita=liga, cor_forca=forca)
            arq = os.path.join(TMP, f'{d}_{nome}.mp4')
            motor.renderizar(lv.plano_de(p, prep), arq, lv.PERMITIDAS)
            s = criticos.ler_video(arq)
            m = medir.medir(arq, None, miniaturas=False)
            ev = sorted([c['inicio_s'] for c in m['cenas'][1:]] + m.get('trocas_escondidas_s', []))
            som = m.get('som')
            j = banca.julgar(s, alvo, dict(ctx, trocas_saida_s=ev, cortes_saida=m['ritmo']['cortes'],
                                           som_saida=bool(som and som.get('db_medio', -99) > -60)))
            dd = {c['critico']: c['nota'] for c in j['criticas']}
            linha[nome] = {'nota': j['nota'], **{k: dd.get(k) for k in OLHAR}}
        feitos.append(linha)
        print(d, ' '.join(f"{n} {linha[n]['nota']:.4f}" for n, _, _ in VARIANTES), flush=True)
        json.dump({'atualizado': time.strftime('%Y-%m-%d %H:%M:%S'), 'itens': feitos}, open(SAIDA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if set(todos) <= {f['id'] for f in feitos}:
        open(os.path.join(lv.PASTA, 'TESTE_cor_receita_26nov_FIM.txt'), 'w', encoding='utf-8').write(time.strftime('%Y-%m-%d %H:%M:%S'))
    if feitos:
        for n, _, _ in VARIANTES:
            print(f'RESUMO {n}: {sum(f[n]["nota"] for f in feitos) / len(feitos):.4f} em {len(feitos)} vídeos', flush=True)
        print('com cor melhor que sem:', sum(max(f['cor_0.5']['nota'], f['cor_0.9']['nota']) > f['sem_cor']['nota'] + 1e-4 for f in feitos), flush=True)


if __name__ == '__main__':
    main()
