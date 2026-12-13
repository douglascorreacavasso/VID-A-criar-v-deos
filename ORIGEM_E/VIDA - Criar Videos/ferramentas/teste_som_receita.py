# -*- coding: utf-8 -*-
"""Teste medido do SOM PELA RECEITA (Claude, 25/11/2026): para cada vídeo, pega a melhor receita do braço B do teste A x B,
renderiza duas vezes, só mudando o som (efeitos fixos x receita medida no site), e julga as duas com a mesma banca.
Uso: python teste_som_receita.py [--max N]. Saída: laco_vida\\TESTE_som_receita_25nov.json"""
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

SAIDA = os.path.join(lv.PASTA, 'TESTE_som_receita_25nov.json')
TMP = os.path.join(lv.PASTA, '_teste_som')


def main():
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 99
    os.makedirs(TMP, exist_ok=True)
    feitos = json.load(open(SAIDA, encoding='utf-8')).get('itens', []) if os.path.exists(SAIDA) else []
    ja = {f['id'] for f in feitos}
    banca = criticos.banca_video()
    for d in sorted(os.listdir(lv.PASTA)):
        est = os.path.join(lv.PASTA, d, 'teste_ab25nov_B', 'estado.json')
        if d in ja or not os.path.exists(est) or len(feitos) >= mx:
            continue
        prep = lv.preparar(d)
        if not prep['som_alvo'] or not prep.get('som_receita'):
            feitos.append({'id': d, 'pulado': 'o vídeo do site não tem som'})
            continue
        alvo = criticos.ler_video(prep['alvo'])
        ctx = {'trocas_alvo_s': prep['eventos'][:30], 'som_alvo': prep['som_alvo'], 'cortes_alvo': prep['cortes_alvo']}
        if prep['mov_do_alvo']:
            ctx['pesos_zero'] = ['movimento da figura', 'silhueta', 'posição da figura', 'tamanho da figura']
        banca.calibrar(alvo, ctx)
        p0 = dict(lv.BASE, **json.load(open(est, encoding='utf-8'))['melhor_params'])
        linha = {'id': d}
        for nome, liga, grade in (('efeitos_fixos', False, False), ('receita', True, False), ('receita_com_grade', True, True)):
            p = dict(p0, som_receita=liga, som_batida_grade=grade)
            arq = os.path.join(TMP, f'{d}_{nome}.mp4')
            motor.renderizar(lv.plano_de(p, prep), arq, lv.PERMITIDAS)
            s = criticos.ler_video(arq)
            m = medir.medir(arq, None, miniaturas=False)
            ev = sorted([c['inicio_s'] for c in m['cenas'][1:]] + m.get('trocas_escondidas_s', []))
            som = m.get('som')
            j = banca.julgar(s, alvo, dict(ctx, trocas_saida_s=ev, cortes_saida=m['ritmo']['cortes'],
                                           som_saida=bool(som and som.get('db_medio', -99) > -60)))
            dd = {c['critico']: c['nota'] for c in j['criticas']}
            linha[nome] = {'nota': j['nota'], **{k: dd.get(k) for k in dd if k.startswith('áudio') or k == 'som'}}
        feitos.append(linha)
        print(d, linha['efeitos_fixos']['nota'], '->', linha['receita']['nota'], '/ com grade', linha['receita_com_grade']['nota'], flush=True)
        json.dump({'atualizado': time.strftime('%Y-%m-%d %H:%M:%S'), 'itens': feitos}, open(SAIDA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    todos = [d for d in os.listdir(lv.PASTA) if os.path.exists(os.path.join(lv.PASTA, d, 'teste_ab25nov_B', 'estado.json'))]
    if set(todos) <= {f['id'] for f in feitos}:
        open(os.path.join(lv.PASTA, 'TESTE_som_receita_25nov_FIM.txt'), 'w', encoding='utf-8').write(time.strftime('%Y-%m-%d %H:%M:%S'))
    ok = [f for f in feitos if 'receita_com_grade' in f]
    if ok:
        a = sum(f['efeitos_fixos']['nota'] for f in ok) / len(ok)
        b = sum(f['receita']['nota'] for f in ok) / len(ok)
        c = sum(max(f['receita']['nota'], f['receita_com_grade']['nota']) for f in ok) / len(ok)
        print(f'RESUMO {len(ok)} vídeos: efeitos fixos {a:.4f} -> receita {b:.4f} -> melhor das duas receitas {c:.4f}; '
              f'receita melhor que fixos em {sum(max(f["receita"]["nota"], f["receita_com_grade"]["nota"]) > f["efeitos_fixos"]["nota"] + 1e-4 for f in ok)}', flush=True)


if __name__ == '__main__':
    main()
