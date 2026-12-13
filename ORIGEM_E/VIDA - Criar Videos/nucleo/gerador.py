# -*- coding: utf-8 -*-
"""Movimento de verdade no VID&A: GRAFO PRIMEIRO, modelo de fora como RESERVA (Claude, 26/11/2026).

Decisão do doug (26/11): os modelos de fora (Wan2.2) servem por hora, até o grafo do VID&A aprender a fazer os mesmos efeitos.
Como funciona um pedido ("uma criança correndo", ou uma foto para animar):
  1. o pedido vira um EFEITO (nó efeito_<nome> no vida.gep.sqlite) e uma FAMÍLIA de movimento (correr, balançar, ...);
  2. decidir(): o grafo olha as notas que ele mesmo já tirou naquele efeito. Se a nota do grafo sozinho chegou a 90 % da nota do
     modelo (com pelo menos 3 notas de cada), o GRAFO faz; senão o MODELO faz (é o portão de 25/11, SIMULACAO_GERADOR_HIBRIDO);
  3. o modelo roda fora do processo do VID&A (E:\\PROJETOS\\_COMUM\\MOTOR_VIDEO_ABERTO), com a vaga pesada;
  4. o vídeo gerado é MEDIDO (movimento por fluxo óptico + esqueleto DWPose) e tudo vai para o grafo: pedido, regulagens,
     medidas, tempo; o arquivo do modelo entra com origem modelo_externo_alvo (alvo, não conhecimento);
  5. modo sombra: quando há foto, o grafo tenta o mesmo efeito sozinho (motor 2,5D do VID&A, segundos) e mede a
     semelhança com o vídeo do modelo. Essa distância é o quanto falta; a nota do doug nos dois decide o portão.
"""
import json
import os
import re
import subprocess
import time
import unicodedata
import urllib.request

MOTOR_DIR = os.environ.get('VIDA_MOTOR_VIDEO', r'E:\PROJETOS\_COMUM\MOTOR_VIDEO_ABERTO')
MOTOR_PY = os.path.join(MOTOR_DIR, 'venv', 'Scripts', 'python.exe')
MOTOR_SCRIPT = os.path.join(MOTOR_DIR, 'gerar_wan.py')
FONTE_MODELO = 'fonte_modelo_wan22_ti2v_5b'
FONTE_GRAFO = 'fonte_grafo_vida'
# regulagens que cabem na 3060 (12 GB). 'rapido' é o padrão dos testes; '720p' é a resolução nativa do modelo (bem mais lento)
FORMATOS = {'deitado': (832, 480), 'em_pe': (480, 832), 'quadrado': (640, 640), '720p_deitado': (1280, 704), '720p_em_pe': (704, 1280)}
PADRAO = {'formato': 'deitado', 'quadros': 49, 'passos': 30, 'guia': 5.0, 'semente': 42, 'fps': 24}
PORTAO = {'fracao': 0.9, 'minimo_notas': 3}
FAMILIAS = [  # (família, palavras): casa se a palavra é igual, ou começa com ela quando ela tem 4 letras ou mais
    ('correr', ('corr', 'run', 'runs', 'running', 'jogging')), ('andar', ('anda', 'andando', 'caminh', 'walk', 'passeando')),
    ('pular', ('pula', 'pulando', 'pulo', 'salta', 'saltando', 'jump')), ('dancar', ('danca', 'dancando', 'dance', 'baila')),
    ('balancar', ('balanc', 'vento', 'brisa', 'sway', 'wind', 'ondula')),
    ('girar', ('gira', 'girando', 'girar', 'gire', 'rodopi', 'spin', 'spinning', 'rotat')),
    ('voar', ('voa', 'voando', 'voar', 'voo', 'fly', 'flying')), ('nadar', ('nada', 'nadando', 'nadar', 'swim')),
    ('acenar', ('acen', 'wave', 'waving', 'tchau')), ('sorrir', ('sorri', 'sorrindo', 'smil', 'laugh', 'rindo')),
    ('agua', ('agua', 'mar', 'onda', 'ondas', 'chuva', 'chove', 'rio', 'water', 'rain', 'cachoeira')),
    ('fogo', ('fogo', 'fogueira', 'chama', 'chamas', 'fire', 'flame')), ('olhar', ('olha', 'olhando', 'pisca', 'piscando', 'look', 'blink')),
]
PALAVRAS_VAZIAS = set('a o as os um uma uns umas de do da dos das no na nos nas em ao aos com para por e que se sua seu the an of in on at to with and is'.split())


def caminho_cv(p):
    """O OpenCV não abre caminho com acento ou travessão (a pasta 'VID&A – criar  vídeos'): usa o nome curto do Windows."""
    if not p or str(p).isascii():
        return p
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024):
            return buf.value
    except Exception:
        pass
    return p


def _slug(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '_', s).strip('_')


def efeito_do_pedido(pedido, modo):
    """('girassol_balancando_vento', 'balancar'): nome curto do efeito + família de movimento (para o grafo generalizar)."""
    todas = [p for p in _slug(pedido).split('_') if p]
    so_igual = {'gira', 'gire', 'nada', 'olha', 'pula', 'mar', 'rio', 'voa', 'voo'}     # 'girassol' não é girar; 'nada' é "nada"
    fam = next((f for f, raizes in FAMILIAS if any(w == r or (len(r) >= 4 and r not in so_igual and w.startswith(r))
                                                   for w in todas for r in raizes if r != 'nada')), 'movimento_livre')
    palavras = [p for p in todas if p not in PALAVRAS_VAZIAS][:4]
    nome = '_'.join(palavras) or 'sem_nome'
    if modo == 'i2v':
        nome = 'foto_' + nome
    return nome[:60], fam


# ------------------------------------------------------------------ pedido em português -> frase de vídeo em inglês
def traduzir(pedido, modelo='gemma3:4b', espera=90):
    """O Wan2.2 entende melhor inglês. Usa o Ollama local (descarrega da placa logo depois: keep_alive 0).
    Sem Ollama, devolve o pedido como veio (o UMT5 é multilíngue)."""
    instr = ('Rewrite this video request as ONE English prompt for a text-to-video model (40 to 70 words): subject, its motion '
             '(clear and continuous), setting, light, camera. Keep exactly what was asked, add nothing contradictory. '
             'Output only the prompt.\nRequest: ' + str(pedido)[:600])
    try:
        corpo = json.dumps({'model': modelo, 'prompt': instr, 'stream': False, 'keep_alive': 0,
                            'options': {'temperature': 0.2, 'num_predict': 160}}).encode()
        r = urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/generate', corpo,
                                                          {'Content-Type': 'application/json'}), timeout=espera)
        t = json.loads(r.read().decode('utf-8')).get('response', '').strip().strip('"')
        t = re.sub(r'\s+', ' ', t)
        if 15 <= len(t) <= 900:
            return t, f'ollama:{modelo}'
    except Exception as ex:
        return str(pedido), f'sem tradução ({type(ex).__name__})'
    return str(pedido), 'sem tradução (resposta vazia)'


# ------------------------------------------------------------------ medir o movimento (o que o grafo aprende)
def medir_movimento(video, max_lado=256):
    """Fluxo óptico (Farneback) em tamanho pequeno: quanto mexe, onde mexe (centro x borda), direção e ritmo (oscilação)."""
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(caminho_cv(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    ant, mags, fx_med, frac, centro, borda, angs = None, [], [], [], [], [], []
    while True:
        ok, q = cap.read()
        if not ok:
            break
        h, w = q.shape[:2]
        e = max_lado / max(h, w)
        g = cv2.cvtColor(cv2.resize(q, (int(w * e), int(h * e))), cv2.COLOR_BGR2GRAY)
        if ant is not None:
            fl = cv2.calcOpticalFlowFarneback(ant, g, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            m = np.linalg.norm(fl, axis=2)
            H, W = m.shape
            mags.append(float(m.mean()))
            fx_med.append(float(fl[..., 0].mean()))
            frac.append(float((m > 0.5).mean()))
            c = m[H // 4:3 * H // 4, W // 4:3 * W // 4]
            centro.append(float(c.mean()))
            borda.append(float((m.sum() - c.sum()) / max(1, m.size - c.size)))
            angs.append(float(np.arctan2(fl[..., 1].mean(), fl[..., 0].mean())))
        ant = g
    cap.release()
    if len(mags) < 4:
        return {'quadros': len(mags)}
    s = np.array(fx_med) - np.mean(fx_med)
    esp = np.abs(np.fft.rfft(s))
    fr = np.fft.rfftfreq(len(s), 1 / fps)
    k = 1 + int(esp[1:].argmax()) if len(esp) > 2 else 0
    return {'quadros': len(mags) + 1, 'fps': round(fps, 2), 'movimento_medio': round(float(np.mean(mags)), 4),
            'movimento_pico': round(float(np.max(mags)), 4), 'area_que_mexe': round(float(np.mean(frac)), 4),
            'centro_sobre_borda': round(float(np.mean(centro) / max(1e-6, np.mean(borda))), 3),
            'direcao_graus': round(float(np.degrees(np.arctan2(np.mean(np.sin(angs)), np.mean(np.cos(angs))))), 1),
            'oscilacao_hz': round(float(fr[k]), 3) if k else 0.0, 'oscilacao_forca': round(float(esp[k] / (esp[1:].sum() + 1e-9)), 3) if k else 0.0,
            'constancia': round(float(1 - np.std(mags) / (np.mean(mags) + 1e-6)), 3)}


def semelhanca(a, b):
    """0 a 1: quão parecido é o movimento de dois vídeos (mesmas medidas acima)."""
    import math
    if not a or not b or 'movimento_medio' not in a or 'movimento_medio' not in b:
        return None
    partes = []
    for k, escala in (('movimento_medio', 1.0), ('area_que_mexe', 0.3), ('centro_sobre_borda', 1.0), ('oscilacao_hz', 1.0), ('constancia', 0.5)):
        x, y = float(a.get(k, 0)), float(b.get(k, 0))
        partes.append(math.exp(-abs(x - y) / (escala * max(abs(x), abs(y), 1e-3))))
    return round(sum(partes) / len(partes), 3)


# ------------------------------------------------------------------ portão: grafo primeiro
def estado_do_efeito(GRAFO, efeito):
    """Notas que o grafo já tem para este efeito, separadas por quem fez (modelo x grafo)."""
    def fn():
        c = GRAFO.g.con
        alvo = f'%"vida:efeito_{efeito}"%'
        out = {}
        for fonte in (FONTE_MODELO, FONTE_GRAFO):
            r = c.execute('SELECT COUNT(*), AVG(nota) FROM gep_episodios WHERE nos LIKE ? AND nos LIKE ? AND nota IS NOT NULL',
                          (alvo, f'%"vida:{fonte}"%')).fetchone()
            t = c.execute('SELECT COUNT(*) FROM gep_episodios WHERE nos LIKE ? AND nos LIKE ?', (alvo, f'%"vida:{fonte}"%')).fetchone()
            out[fonte] = {'feitos': t[0], 'com_nota': r[0], 'nota_media': round(r[1], 3) if r[1] is not None else None}
        return out
    try:
        return GRAFO._chamar(fn)
    except Exception as ex:
        return {'erro': repr(ex)[:200]}


def decidir(GRAFO, efeito, forcar=None):
    if forcar in ('grafo', 'modelo'):
        return {'caminho': forcar, 'motivo': f'pedido: {forcar}'}
    e = estado_do_efeito(GRAFO, efeito)
    if 'erro' in e:
        return {'caminho': 'modelo', 'motivo': 'grafo indisponível: ' + e['erro'], 'estado': e}
    m, g = e[FONTE_MODELO], e[FONTE_GRAFO]
    if g['com_nota'] >= PORTAO['minimo_notas'] and m['com_nota'] >= PORTAO['minimo_notas'] and \
            g['nota_media'] >= PORTAO['fracao'] * m['nota_media']:
        return {'caminho': 'grafo', 'estado': e,
                'motivo': f"o grafo já tira {g['nota_media']:.2f} neste efeito, {g['nota_media'] / m['nota_media']:.0%} da nota do modelo"}
    falta = (f"grafo {g['com_nota']} nota(s), média {g['nota_media']}; modelo {m['com_nota']} nota(s), média {m['nota_media']}")
    return {'caminho': 'modelo', 'estado': e, 'motivo': 'o grafo ainda não passou no portão deste efeito (' + falta + '); o modelo de fora faz'}


# ------------------------------------------------------------------ a tentativa do próprio grafo (sombra, segundos)
def plano_do_grafo(imagem, medidas, largura, altura, segundos):
    """Plano do motor 2,5D do VID&A a partir das medidas aprendidas: muito movimento no centro = câmera na mão com
    profundidade; oscilação = balanço; pouco movimento = aproximar devagar."""
    mm = (medidas or {}).get('movimento_medio', 0.3)
    osc = (medidas or {}).get('oscilacao_forca', 0)
    cam = 'na_mao' if mm > 0.8 else 'zoom_in'
    return {'formato': {'largura': largura, 'altura': altura, 'fps': 24}, 'qualidade': 'previa', 'som': {'sfx': []},
            'cenas': [{'imagem': imagem, 'duracao': max(1.0, segundos), 'camera': cam, 'intensidade': min(1.0, 0.3 + mm / 2),
                       'paralaxe': True, 'balanco': min(1.0, osc * 3), 'tremor': min(0.6, mm / 4), 'transicao': 'corte'}]}


# ------------------------------------------------------------------ rodar o modelo de fora
def rodar_modelo(pedido_json, log_txt, prog=None, cancelar=None, tempo_max_s=3 * 3600):
    """Roda gerar_wan.py no venv do motor. Progresso pelos 'passo i/n' da saída. Devolve o código de saída."""
    with open(log_txt, 'a', encoding='utf-8') as lg:
        lg.write(time.strftime('\n=== %d/%m %H:%M:%S ===\n'))
        p = subprocess.Popen([MOTOR_PY, '-X', 'utf8', '-u', MOTOR_SCRIPT, '--pedido', pedido_json, '--pose'], cwd=MOTOR_DIR,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        t0 = time.time()
        for linha in p.stdout:
            lg.write(linha)
            lg.flush()
            m = re.search(r'passo (\d+)/(\d+)', linha)
            if m and prog:
                prog(0.1 + 0.8 * int(m.group(1)) / int(m.group(2)))
            if (cancelar and cancelar()) or time.time() - t0 > tempo_max_s:
                p.kill()
                raise InterruptedError('cancelado' if cancelar and cancelar() else 'passou do tempo máximo')
        return p.wait()


# ------------------------------------------------------------------ gravar no grafo
def registrar(GRAFO, pedido, efeito, familia, fonte, saida, regs, mov, pose=None, motor=None, sombra=None, prompt_en=None):
    """Um episódio por vídeo, com o pedido, as regulagens e as medidas; a nota do doug entra depois por GRAFO.avaliar()."""
    def fn():
        g = GRAFO.g
        with g.lote():
            ne = g.no(f'efeito_{efeito}', f'efeito pedido: {pedido}'[:200], tipo='conceito', camada='efeito', origem='uso_programa')
            nf = g.no(f'movimento_{familia}', f'família de movimento: {familia}', tipo='conceito', camada='movimento', origem='uso_programa')
            g.aresta(ne, nf, 'eh', 1.0, origem='uso_programa')
            if fonte == FONTE_MODELO:
                nfo = g.no(FONTE_MODELO, 'modelo de fora Wan2.2-TI2V-5B (Apache-2.0), reserva até o grafo aprender', tipo='entidade',
                           camada='fonte', origem='modelo_externo_alvo')
                arq = g.no_arquivo(saida, f'vídeo do modelo de fora para "{pedido[:80]}"', origem='modelo_externo_alvo')
            else:
                nfo = g.no(FONTE_GRAFO, 'o próprio grafo do VID&A (motor 2,5D com o que aprendeu)', tipo='entidade', camada='fonte',
                           origem='uso_programa')
                arq = g.no_arquivo(saida, f'tentativa do grafo para "{pedido[:80]}"', origem='uso_programa')
            sha = json.loads(g.con.execute('SELECT fatos FROM gep_nos WHERE id=?', (arq,)).fetchone()[0])['sha256']
            fatos = {'derivado_de': sha, 'regulagens': regs, 'movimento': mov, 'pose': pose, 'prompt_en': (prompt_en or '')[:400],
                     'tempo_s': (motor or {}).get('total_s'), 'vram_gb': (motor or {}).get('vram_pico_gb'), 'sombra': sombra}
            rec = g.no(f'receita_{fonte[:12]}_{sha[:12]}', f'receita medida: {efeito} ({fonte})', tipo='receita', camada='efeito_receita',
                       fatos=fatos, origem='uso_programa')
            g.aresta(rec, ne, 'receita_de', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
            g.aresta(rec, arq, 'exemplo_de', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
            g.aresta(rec, nfo, 'usa', 1.0, origem='uso_programa')
            nos = [ne, nf, nfo, rec, arq]
            for k in ('movimento_medio', 'area_que_mexe', 'centro_sobre_borda', 'oscilacao_hz', 'constancia'):
                if mov and k in mov:
                    nos.append(g.variavel(f'{efeito}_{k}'[:100], mov[k], unidade='', de=ne, origem='uso_programa'))
            for k in ('passada_hz', 'vel_tornozelos', 'vel_pulsos', 'quadril_sobe_desce'):
                if pose and pose.get(k) is not None:
                    nos.append(g.variavel(f'{efeito}_{k}'[:100], pose[k], unidade='', de=ne, origem='uso_programa'))
            for k in ('passos', 'guia', 'quadros'):
                if k in regs:
                    nos.append(g.variavel(f'regulagem_{k}', regs[k], de=nfo, origem='uso_programa'))
            if sombra and sombra.get('semelhanca') is not None:
                nos.append(g.variavel(f'{efeito}_semelhanca_grafo', sombra['semelhanca'], 0, 1, de=ne, origem='uso_programa'))
            return g.episodio(entrada=f'[{fonte}] {pedido}'[:600], saida_arquivo=saida, nos=list(dict.fromkeys(nos)), origem='uso_programa')
    return GRAFO._chamar(fn, espera=120)


# ------------------------------------------------------------------ o pedido inteiro
def fazer(GRAFO, pedido, saida_base, imagem=None, regs=None, prog=None, cancelar=None, forcar=None, sombra=True,
          renderizar=None, permitidas=()):
    """saida_base: caminho sem extensão (ex.: ...\\saidas\\0007_modelo_26nov_2010). Devolve a ficha (o mesmo formato das saídas).
    renderizar: motor.renderizar do VID&A (para a tentativa do grafo). Quem chama cuida da vaga pesada."""
    prog = prog or (lambda x: None)
    modo = 'i2v' if imagem else 't2v'
    r = dict(PADRAO, **{k: v for k, v in (regs or {}).items() if k in PADRAO})
    L, A = FORMATOS.get(r['formato'], FORMATOS['deitado'])
    if imagem and r['formato'] == 'deitado' and not (regs or {}).get('formato'):
        try:
            from PIL import Image
            with Image.open(imagem) as im:
                w, h = im.size
            L, A = FORMATOS['em_pe'] if h > w * 1.15 else FORMATOS['quadrado'] if h > w * 0.87 else FORMATOS['deitado']
        except Exception:
            pass
    efeito, familia = efeito_do_pedido(pedido, modo)
    dec = decidir(GRAFO, efeito, forcar)
    ficha = {'modo': 'modelo_' + modo, 'entrada': pedido, 'efeito': efeito, 'familia': familia, 'decisao': dec,
             'criado': time.strftime('%Y-%m-%dT%H:%M:%S'), 'nota': None, 'defeitos': [], 'imagem': imagem,
             'origem': 'VID&A (fora do Nerael): grafo primeiro, Wan2.2 de reserva'}
    if dec['caminho'] == 'grafo':
        if not (imagem and renderizar):
            dec = {'caminho': 'modelo', 'motivo': 'o grafo passou no portão, mas sem foto ele ainda não cria do nada; o modelo faz'}
            ficha['decisao'] = dec
        else:
            saida = saida_base + '.mp4'
            plano = plano_do_grafo(imagem, None, L, A, r['quadros'] / r['fps'])
            renderizar(plano, saida, permitidas, prog, cancelar)
            mov = medir_movimento(saida)
            ficha.update(arquivo=saida, fonte=FONTE_GRAFO, regulagens=r, movimento=mov, plano=plano)
            ficha['episodio_gep'] = registrar(GRAFO, pedido, efeito, familia, FONTE_GRAFO, saida, r, mov)
            return ficha
    # ---- modelo de fora
    prog(0.02)
    prompt_en, via = traduzir(pedido)
    if modo == 'i2v' and via.startswith('sem'):
        prompt_en = pedido
    ficha.update(prompt_en=prompt_en, traducao=via)
    saida = saida_base + '.mp4'
    pj = saida_base + '_pedido_motor.json'
    with open(pj, 'w', encoding='utf-8') as f:
        json.dump({'modo': modo, 'prompt': prompt_en, 'imagem': imagem, 'saida': saida, 'largura': L, 'altura': A,
                   'quadros': r['quadros'], 'passos': r['passos'], 'guia': r['guia'], 'semente': r['semente'], 'fps': r['fps']},
                  f, ensure_ascii=False, indent=1)
    t0 = time.time()
    rc = rodar_modelo(pj, saida_base + '_motor.log', prog, cancelar)
    if rc != 0 or not os.path.exists(saida):
        raise RuntimeError(f'o motor de vídeo saiu com código {rc}; veja {saida_base}_motor.log')
    try:
        with open(saida_base + '_motor.json', encoding='utf-8') as f:
            motor = json.load(f)
    except Exception:
        motor = {}
    prog(0.92)
    mov = medir_movimento(saida)
    sb = None
    if sombra and imagem and renderizar:     # o grafo tenta o mesmo efeito, só para medir quanto falta
        try:
            sp = saida_base + '_grafo_tenta.mp4'
            renderizar(plano_do_grafo(imagem, mov, L, A, r['quadros'] / r['fps']), sp, permitidas, None, cancelar)
            mg = medir_movimento(sp)
            sb = {'arquivo': sp, 'movimento': mg, 'semelhanca': semelhanca(mov, mg)}
        except Exception as ex:
            sb = {'erro': repr(ex)[:200]}
    regs_ok = dict(r, largura=L, altura=A)
    ficha.update(arquivo=saida, fonte=FONTE_MODELO, regulagens=regs_ok, movimento=mov, pose=motor.get('pose'), motor=motor,
                 sombra=sb, minutos=round((time.time() - t0) / 60, 1))
    ficha['episodio_gep'] = registrar(GRAFO, pedido, efeito, familia, FONTE_MODELO, saida, regs_ok, mov, motor.get('pose'), motor, sb, prompt_en)
    if sb and sb.get('arquivo') and os.path.exists(sb['arquivo']):
        try:
            sb['episodio_gep'] = registrar(GRAFO, pedido, efeito, familia, FONTE_GRAFO, sb['arquivo'], regs_ok, sb['movimento'])
        except Exception as ex:
            sb['aviso_grafo'] = repr(ex)[:200]
    prog(1.0)
    return ficha
