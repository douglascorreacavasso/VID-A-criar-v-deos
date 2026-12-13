# -*- coding: utf-8 -*-
"""Laço automático do VID&A (Claude, 17/11/2026): para cada vídeo do corpus, refaz a réplica, a banca de 21 críticos julga
contra o vídeo do PixVerse (ALVO), e só fica o que sobe. Roda sozinho, sem Claude, pelo executor.

Uso: python laco_vida.py [--ciclos 40] [--horas 1.5] [--so ID] [--continuar]
- Cada execução dá uma volta: `--ciclos` por vídeo, um vídeo depois do outro. O executor chama de novo (rodar sempre).
- Parar com calma: criar laco_vida\\PARAR.txt.
- Estado por vídeo: E:\\PROJETOS NERAEL\\10 - VID&A (videos)\\laco_vida\\<id>\\ (estado.json, historico.jsonl, melhor.mp4).
- Grafo: cada ciclo vira episódio em E:\\NERAEL_GEP\\vida.gep.sqlite com origem simulacao_propria (nunca douglas_feedback).

25/11 USO DO APRENDIDO (nucleo/aprendido.py): o laço lê a camada conhecimento_minerado do grafo, começa pelas receitas de
vídeos parecidos e, quando o pior crítico é X, mexe primeiro no que já consertou X. `--sem_aprendido` volta ao jeito antigo.
TESTE MEDIDO: `--teste NOME --braco A|B` roda em pasta separada (<id>\\teste_NOME_A|B), sem gravar no grafo e sem minerar:
A = fábrica + sorteio (como era); B = aprendido deixando o próprio vídeo de fora. Mesma semente e mesmo nº de ciclos.
"""
import json
import os
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import corpus, criticos, grafo, laco, medir, motor  # noqa: E402

PASTA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\laco_vida'
PARAR = os.path.join(PASTA, 'PARAR.txt')
PERMITIDAS = [corpus.CORPUS, r'E:\PROJETOS NERAEL\10 - VID&A (videos)']

try:
    sys.path.insert(0, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\FABRICA_REGRAS_V1\DESTILACAO_PAGINADA_V1')
    import paginacao
    paginacao.limitar(os.getpid(), 3)
except Exception:
    pass

ESPACO = {
    'usar_manequim': ('bool',), 'usar_cenario': ('bool',), 'modo_vestir': ('escolha', ['linhas', 'rigido']),
    'limiar': ('inteiro', 10, 70), 'nucleo': ('inteiro', 1, 13), 'suav': ('inteiro', 0, 3),
    'escala': ('real', 0.6, 1.4), 'dx': ('real', -0.2, 0.2), 'dy': ('real', -0.2, 0.2), 'escala_figura': ('real', 0.4, 1.0),
    'transicao': ('escolha', ['corte', 'dissolver', 'cortina', 'flash', 'fade_preto', 'giro', 'deslizar', 'match_cut']),
    'trans_dur': ('real', 0.1, 1.2), 'camera': ('escolha', ['fixa', 'zoom_in', 'zoom_out', 'pan', 'tilt', 'na_mao', 'travelling', 'orbita']),
    'intensidade': ('real', 0.0, 1.0), 'brilho': ('real', -0.6, 0.6), 'contraste': ('real', -0.6, 0.6),
    'temperatura': ('real', -0.6, 0.6), 'saturacao': ('real', -0.8, 0.6), 'vinheta': ('real', 0.0, 0.8), 'deslocar': ('real', -0.6, 0.6),
    # 17/11 (agentes críticos, itens 6 e 11): ventilador girando que esconde a troca e enquadramento do quarto
    'ventilador': ('bool',), 'borrao': ('real', 0.0, 20.0), 't_clique': ('real', 0.3, 1.6),
    'zoom_cenario': ('real', 1.0, 1.8), 'cen_y': ('real', 0.3, 0.75),
    # 18/11 (pedido do doug: conferir o áudio contra o do site): batida no BPM medido do site pelo OUVIDO do ORFEU
    'som_batida': ('bool',), 'som_ambiente': ('bool',), 'som_whoosh': ('bool',), 'som_bpm_fator': ('escolha', [0.5, 1.0, 2.0]),
    # 25/11: roupa inteira (foto de estúdio sem pedestal) no lugar e tamanho da pessoa MEDIDOS no alvo (nucleo/figura_cena.py)
    'figura_medida': ('bool',), 'balanco': ('real', 0.0, 1.0), 'usar_rosto': ('bool',),
    # 25/11: som pela receita medida no site (nucleo/som_receita.py): leito no timbre e volume do site + batidas nos lugares dele
    'som_receita': ('bool',), 'som_leito': ('real', 0.0, 1.5), 'som_batidas_peso': ('real', 0.0, 1.5), 'som_batida_grade': ('bool',),
    # 26/11: cor e luz de cada cena pela receita medida no site (nucleo/cor_receita.py)
    'cor_receita': ('bool',), 'cor_forca': ('real', 0.0, 1.0),
}
BASE = {'usar_manequim': True, 'usar_cenario': True, 'modo_vestir': 'rigido', 'limiar': 28, 'nucleo': 5, 'suav': 1, 'escala': 1.0, 'dx': 0.0, 'dy': 0.0,
        'escala_figura': 0.82, 'transicao': 'cortina', 'trans_dur': 0.5, 'camera': 'fixa', 'intensidade': 0.3, 'brilho': 0.0,
        'contraste': 0.0, 'temperatura': 0.0, 'saturacao': 0.0, 'vinheta': 0.0, 'deslocar': 0.0,
        'ventilador': True, 'borrao': 8.0, 't_clique': 0.85, 'zoom_cenario': 1.4, 'cen_y': 0.3,
        'som_batida': True, 'som_ambiente': False, 'som_whoosh': True, 'som_bpm_fator': 1.0,
        'figura_medida': True, 'balanco': 0.3, 'usar_rosto': True, 'som_receita': True, 'som_leito': 1.0, 'som_batidas_peso': 1.0, 'som_batida_grade': False,
        'cor_receita': False, 'cor_forca': 0.5}   # 26/11: cor pela receita empatou em 4 vídeos (0,554 x 0,553): desligada de partida, o laço liga só onde sobe


def preparar(id_):
    """lê o estudo do vídeo e devolve o que o gerador e a banca precisam (correções dos 12 agentes críticos, 17/11)."""
    from nucleo import composicao
    d = corpus.pasta(id_)
    med = json.load(open(os.path.join(d, 'estudo', 'medidas.json'), encoding='utf-8'))
    arq_ped = os.path.join(d, 'pedido.txt')
    pedido = open(arq_ped, encoding='utf-8').read() if os.path.exists(arq_ped) else ''
    comp = composicao.ler(pedido)                    # papéis com a precedência nova (roupa x rosto x cenário)
    papel = {k: v.get('papel') for k, v in (comp.get('referencias') or {}).items()}
    fotos = corpus.fotos_de(id_)

    def num(r):
        return int(''.join(ch for ch in r if ch.isdigit()) or 0)

    def foto(n):
        return fotos[n - 1] if 1 <= n <= len(fotos) else None

    cenario = next((foto(num(k)) for k, v in papel.items() if v == 'cenario' and k.startswith('@image')), None)
    rosto = next((foto(num(k)) for k, v in papel.items() if v == 'identidade' and k.startswith('@image')), None)
    # roupas NA ORDEM DOS TRECHOS do pedido (antes: ordem alfabética dos arquivos, errada em 4 de 5 trechos)
    figuras = []
    for t in sorted(comp.get('trechos') or [], key=lambda t: t['t0']):
        for r in t.get('refs', []):
            if r.startswith('@image') and papel.get(r) not in ('cenario', 'identidade') and foto(num(r)):
                figuras.append(foto(num(r)))
                break
    if not figuras:
        figuras = [f for f in fotos if f not in (cenario, rosto)] or fotos
    if not figuras:
        figuras = [os.path.join(d, x) for x in os.listdir(d) if x.startswith('primeiro_quadro')]
    eventos = sorted(set([c['inicio_s'] for c in med['cenas'][1:]] + med.get('trocas_escondidas_s', [])))
    ref_video = os.path.join(d, 'ref_video1.mp4')
    fonte_mov = ref_video if os.path.exists(ref_video) else os.path.join(d, 'resultado.mp4')
    L, A = (144, 256) if med['altura'] >= med['largura'] else (256, 144)
    # o que o estudo já mediu fica travado, não sorteado
    travas = {}
    cams = [c.get('camera') for c in med['cenas']]
    if cams and all(c == 'fixa' for c in cams):
        travas.update(camera='fixa', intensidade=0.0)
    texto = pedido.lower()
    sem_mistura = any(w in texto for w in ('never blend', 'blade', 'nunca mistur', 'sem mistur'))
    return {'id': id_, 'alvo': os.path.join(d, 'resultado.mp4'), 'dur': med['duracao_s'], 'eventos': eventos, 'figuras': figuras,
            'caixas': _caixas(d, eventos, med), 'som_receita': _som_receita(d) if med.get('som') else None,
            'cor_receita': _cor_receita(d, [0.0] + list(eventos[:30]) + [med['duracao_s']]),
            'cenario': cenario, 'rosto': rosto, 'fonte_mov': fonte_mov, 'mov_do_alvo': fonte_mov.endswith('resultado.mp4'), 'L': L, 'A': A,
            'fps': int(round(med.get('fps') or 24)), 'som_alvo': bool(med.get('som')), 'cortes_alvo': med['ritmo']['cortes'],
            'travas': travas, 'sem_mistura': sem_mistura, 'bpm_alvo': _bpm_alvo(os.path.join(d, 'resultado.mp4'))}


def _caixas(d, eventos, med):
    """(25/11) onde está a pessoa em cada cena do alvo. Lê estudo/figuras_por_cena.json; se não existe, mede (só com
    câmera parada e 3+ cenas, que é quando o contraste entre cenas funciona). Lista de {t0, t1, caixa}."""
    arq = os.path.join(d, 'estudo', 'figuras_por_cena.json')
    try:
        if os.path.exists(arq):
            return [c for c in json.load(open(arq, encoding='utf-8')).get('cenas', []) if c.get('caixa')]
        cams = [c.get('camera') for c in med.get('cenas', [])]
        if len(eventos) >= 2 and cams and all(c == 'fixa' for c in cams):
            from nucleo import figura_cena
            lim = [0.0] + [t for t in eventos[:30]] + [med['duracao_s']]
            return [c for c in figura_cena.estudar(d, None, lim) if c.get('caixa')]
    except Exception as ex:
        print('medir figura por cena falhou:', repr(ex)[:160], flush=True)
    return []


def _cor_receita(d, limites):
    try:
        from nucleo import cor_receita
        return cor_receita.do_alvo(d, limites)
    except Exception as ex:
        print('receita de cor falhou:', repr(ex)[:160], flush=True)
        return []


def _som_receita(d):
    try:
        from nucleo import som_receita
        return som_receita.do_alvo(d)
    except Exception as ex:
        print('receita do som falhou:', repr(ex)[:160], flush=True)
        return None


def _bpm_alvo(caminho):
    try:
        from nucleo import criticos_audio
        return criticos_audio.bpm_do_alvo(caminho)
    except Exception:
        return None


def _som(p, prep):
    if not prep['som_alvo']:
        return {'sfx': []}
    if p.get('som_receita') and prep.get('som_receita'):
        # receita medida no site no lugar dos efeitos fixos (o whoosh das trocas continua, se ligado)
        bpm = 0
        if p.get('som_batida_grade') and prep.get('bpm_alvo'):       # a grade de BPM do site por baixo (o OUVIDO do ORFEU confere o ritmo)
            bpm = max(40, min(200, prep['bpm_alvo'] * float(p.get('som_bpm_fator', 1.0))))
        return {'sfx': (['whoosh'] if p.get('som_whoosh', True) else []) + (['batida'] if bpm else []), 'bpm': bpm, 'receita': prep['som_receita'],
                'leito': p.get('som_leito', 1.0), 'batidas_peso': p.get('som_batidas_peso', 1.0)}
    sfx = ['clique'] + (['whoosh'] if p.get('som_whoosh', True) else []) + (['ambiente'] if p.get('som_ambiente') else [])
    bpm = 0
    if p.get('som_batida', True) and prep.get('bpm_alvo'):
        bpm = max(40, min(200, prep['bpm_alvo'] * float(p.get('som_bpm_fator', 1.0))))
        sfx.append('batida')
    return {'sfx': sfx, 'bpm': bpm}


def plano_de(p, prep):
    p = dict(p, **prep['travas'])
    cortes = [0.0] + [max(0.2, min(prep['dur'] - 0.2, t + p['deslocar'])) for t in prep['eventos'][:30]] + [prep['dur']]
    cortes = sorted(set(round(x, 2) for x in cortes))
    cenas = []
    for i, (a, b) in enumerate(zip(cortes, cortes[1:])):
        if b - a < 0.2:
            continue
        c = {'imagem': prep['figuras'][min(len(cenas), len(prep['figuras']) - 1)], 'duracao': round(b - a, 2), 'camera': p['camera'], 'intensidade': p['intensidade'],
             'transicao': 'corte' if not cenas else p['transicao'], 'trans_dur': p['trans_dur'], 'escala_figura': p['escala_figura'],
             'cor': {k: p[k] for k in ('brilho', 'contraste', 'temperatura', 'saturacao', 'vinheta') if abs(p[k]) > 0.01}}
        if p['usar_cenario'] and prep['cenario']:
            c['cenario'] = prep['cenario']
            c['zoom_cenario'] = p.get('zoom_cenario', 1.0)
            c['cen_y'] = p.get('cen_y', 0.5)
        if p.get('cor_receita') and prep.get('cor_receita'):
            from nucleo import cor_receita as _cr
            c['cor_alvo'] = _cr.media_do_video(prep['cor_receita'])
            c['cor_forca'] = p.get('cor_forca', 0.8)
        caixa = None
        if p.get('figura_medida') and prep.get('caixas') and p['usar_cenario'] and prep['cenario']:
            meio = (a + b) / 2
            caixa = next((x['caixa'] for x in prep['caixas'] if x['t0'] <= meio < x['t1']), None)
        if caixa:
            c['figura_caixa'] = caixa
            c['balanco'] = p.get('balanco', 0.0)
            if p.get('usar_rosto') and prep.get('rosto'):
                c['rosto'] = prep['rosto']          # rosto da foto de identidade nos manequins de cabeça lisa
        elif p['usar_manequim']:
            c['manequim'] = {'video': prep['fonte_mov'], 't0': a, 'limiar': p['limiar'], 'nucleo': p['nucleo'], 'suav': p['suav'],
                             'modo': p.get('modo_vestir', 'rigido'), 'escala': p['escala'], 'dx': p['dx'], 'dy': p['dy']}
        cenas.append(c)
    return {'formato': {'largura': prep['L'], 'altura': prep['A'], 'fps': prep['fps']}, 'cenas': cenas or [{'imagem': prep['figuras'][0], 'duracao': prep['dur']}],
            'som': _som(p, prep), 'qualidade': 'previa',
            # pá do ventilador passando em cada troca (só quando o pedido fala de lâmina/pá e o quarto tem cenário)
            'ventilador': ({'trocas': [round(t, 2) for t in cortes[1:-1]], 't_clique': p.get('t_clique', 0.85), 'borrao': p.get('borrao', 8.0)}
                           if p.get('ventilador') and p['usar_cenario'] and prep['cenario'] and prep['sem_mistura'] else None)}


TRAVAS_FIEL = {'usar_manequim': True, 'modo_vestir': 'linhas', 'escala': 1.0, 'dx': 0.0, 'dy': 0.0}


def main():
    a = sys.argv
    ciclos = int(a[a.index('--ciclos') + 1]) if '--ciclos' in a else 40
    horas = float(a[a.index('--horas') + 1]) if '--horas' in a else None
    so = a[a.index('--so') + 1] if '--so' in a else None
    # 20/11 (pedido do doug): modo CÓPIA FIEL — tamanho e movimento da figura iguais ao original, medidos quadro a quadro.
    # O manequim sai do próprio vídeo original (a silhueta de cada quadro), a foto é vestida dentro dela sem escala nem
    # deslocamento, e a banca ganha o crítico "figura quadro a quadro" (nucleo/figura_quadro.py) com peso alto.
    # Estado em <id>\v4_fiel (não mistura com v2/v3).
    # AVISO (teste de 20/11 em 3 vídeos): a medida subiu (silhueta 22 % -> 39 %), mas OLHANDO os quadros a cópia ficou PIOR
    # (rosto esticado e furado): nos vídeos do PixVerse há cortes e câmera andando, e a silhueta tirada pela mediana do fundo
    # não é a pessoa. Não ligar este modo no executor até existir um medidor de figura por cena que acerte a pessoa.
    fiel = '--fiel' in a
    teste = a[a.index('--teste') + 1] if '--teste' in a else None
    braco = a[a.index('--braco') + 1].upper() if '--braco' in a else 'B'
    usar_aprendido = (braco == 'B') if teste else ('--sem_aprendido' not in a and not fiel)
    conhecimento_grafo = None
    if usar_aprendido and not teste:
        from nucleo import aprendido
        conhecimento_grafo = aprendido.conhecimento()
    os.makedirs(PASTA, exist_ok=True)
    g = grafo.Grafo()
    banca = criticos.banca_video()
    if fiel:
        from nucleo import figura_quadro
        banca.criticos.append(criticos.Critico('figura quadro a quadro', figura_quadro.critico, 3.0))
    itens = [i['id'] for i in corpus.listar() if i['estudado'] and (not so or i['id'] == so)]
    fim = time.time() + horas * 3600 if horas else None
    resumo = []
    for id_ in itens:
        if os.path.exists(PARAR) or (fim and time.time() > fim):
            break
        prep = preparar(id_)
        if fiel:
            prep['fonte_mov'], prep['mov_do_alvo'] = prep['alvo'], True
            prep['travas'] = dict(prep['travas'], **TRAVAS_FIEL)
        alvo = criticos.ler_video(prep['alvo'])
        ctx = {'trocas_alvo_s': prep['eventos'][:30], 'som_alvo': prep['som_alvo'], 'cortes_alvo': prep['cortes_alvo']}
        if prep['mov_do_alvo'] and not fiel:      # movimento copiado do alvo (sem @video1): silhueta/posição/tamanho seriam trapaça
            ctx['pesos_zero'] = ['movimento da figura', 'silhueta', 'posição da figura', 'tamanho da figura']
        banca.calibrar(alvo, ctx)    # régua conferida: o alvo contra ele mesmo tem de dar ~1
        espaco = {k: v for k, v in ESPACO.items() if k not in prep['travas']}
        if prep['sem_mistura']:      # "never blend": só corte seco ou lâmina escondendo a troca
            espaco['transicao'] = ('escolha', ['corte', 'cortina'])

        def gerar(p, saida, prep=prep):
            motor.renderizar(plano_de(p, prep), saida, PERMITIDAS)
            return saida

        def julgar(art, alvo=alvo, ctx=ctx):
            s = criticos.ler_video(art)
            m = medir.medir(art, None, miniaturas=False)      # mesma régua do alvo: cortes, trocas e som medidos de verdade
            ev = sorted([c['inicio_s'] for c in m['cenas'][1:]] + m.get('trocas_escondidas_s', []))
            som = m.get('som')
            return banca.julgar(s, alvo, dict(ctx, trocas_saida_s=ev, cortes_saida=m['ritmo']['cortes'],
                                               som_saida=bool(som and som.get('db_medio', -99) > -60)))

        def registrar(p, j, subiu, id_=id_, prep=prep):
            if teste or not g.ok or (prep['mov_do_alvo'] and not fiel):     # teste A/B não entra no grafo      # movimento copiado do alvo não entra no grafo como aprendizado
                return
            plano = plano_de(p, prep)
            ep = g.registrar_criacao(f'laço {id_}: manequim={p["usar_manequim"]} {p["camera"]}/{p["transicao"]}', None, plano, origem='simulacao_propria')
            g.avaliar(ep, j['nota'], (j['criticas'][0]['critica'] if j.get('criticas') else '')[:300],
                      [c['critico'] for c in j.get('criticas', [])[:2] if c['nota'] < 0.4], origem='simulacao_propria')

        base = {k: v for k, v in BASE.items() if k in espaco}
        if prep['sem_mistura']:
            base['transicao'] = 'cortina'
        # v3 (18/11): a banca ganhou os críticos de áudio, então as notas antigas não comparam; começa do melhor da v2
        ant = os.path.join(PASTA, id_, 'v2', 'estado.json')
        if not teste and os.path.exists(ant) and not os.path.exists(os.path.join(PASTA, id_, 'v3', 'estado.json')):
            try:
                velho = json.load(open(ant, encoding='utf-8')).get('melhor_params') or {}
                base.update({k: v for k, v in velho.items() if k in espaco})
            except Exception:
                pass
        if fiel:
            base.update({k: v for k, v in TRAVAS_FIEL.items() if k in base})
        sem, gui, fonte = [], None, None
        if usar_aprendido:
            from nucleo import aprendido
            k = aprendido.conhecimento_de_minerador(excluir=id_) if teste else conhecimento_grafo
            sem = aprendido.sementes(id_, espaco, base, k, prep['travas'])
            if prep['sem_mistura']:
                for sm in sem:
                    if sm.get('transicao') not in ('corte', 'cortina'):
                        sm['transicao'] = 'cortina'
            gui, fonte = aprendido.guia(k), k.get('fonte')
        sub = f'teste_{teste}_{braco}' if teste else ('v4_fiel' if fiel else 'v3')
        semente = (int(id_[-6:]) if id_[-6:].isdigit() else 7) if teste else None
        lc = laco.Laco(gerar, julgar, espaco, os.path.join(PASTA, id_, sub), base=base, aoregistrar=registrar, semente=semente,
                       sementes=sem, guia=gui)
        antes = lc.estado['melhor']['nota'] if lc.estado['melhor'] else None
        lc.rodar(ciclos=max(0, ciclos - lc.estado['ciclos']) if teste else ciclos, horas=None, parar_se=PARAR, log=lambda m, id_=id_: print(id_, m, flush=True))
        m = lc.estado['melhor'] or {}
        resumo.append({'id': id_, 'versao': sub, 'aprendido': fonte, 'sementes': len(sem), 'antes': antes, 'agora': m.get('nota'),
                       'ciclos_total': lc.estado['ciclos'], 'pior': m.get('pior') or (m.get('criticas') or [{}])[0],
                       'movimento_do_alvo': prep['mov_do_alvo'], 'roupas_em_ordem': [os.path.basename(f) for f in prep['figuras']],
                       'criticos_quebrados': [q['critico'] for q in banca.quebrados]})
        laco._gravar(os.path.join(PASTA, f'TESTE_{teste}_{braco}.json' if teste else f'RESUMO_FIEL_{so or "todos"}.json' if fiel else 'RESUMO.json'),
                     {'atualizado': time.strftime('%Y-%m-%d %H:%M:%S'), 'itens': resumo})
    try:                                  # regra do doug (18/11): toda atividade vira regras, fórmulas e receitas no grafo
        if not teste:
            from minerar import main as minerar_main
            minerar_main()
    except Exception as ex:
        print('minerador falhou:', repr(ex)[:200], flush=True)
    print('VOLTA COMPLETA', json.dumps(resumo, ensure_ascii=False)[:2000], flush=True)
    if g.ok:
        g.fechar()
        time.sleep(0.5)


if __name__ == '__main__':
    main()
