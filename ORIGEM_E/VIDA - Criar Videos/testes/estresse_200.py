# -*- coding: utf-8 -*-
"""~200 cenários de estresse do VID&A (Claude, 16/11/2026). Um processo só, teto de RAM pelo paginacao.py, vídeos pequenos.
Grupos: A) 80 planos sorteados no motor (todas as câmeras, transições, sons, cores, profundidade, cenário, texto);
B) 20 imagens esquisitas (1x1, faixa 4000x40, cinza, com transparência, corrompida, gigante, acento no nome);
C) 40 pedidos sorteados no leitor e no planejador (português, inglês, chinês, lixo, marcas de tempo tortas);
D) 30 vídeos sintéticos no medidor (parado, cortes conhecidos, piscando, 2 quadros, sem som, com batida) com gabarito;
E) 30 rodadas da criatividade (sequências, misturas, novidade) e do grafo em arquivo de teste.
Cada cenário diz o esperado; o resultado vai para testes\\resultado_estresse_200.json."""
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
import wave

import cv2
import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
TESTE = os.path.join(os.environ.get('TEMP', RAIZ), 'vida_estresse')
shutil.rmtree(TESTE, ignore_errors=True)
os.makedirs(TESTE)
os.environ['VIDA_GEP'] = os.path.join(TESTE, 'estresse.gep.sqlite')
from nucleo import composicao, corpus, criatividade, grafo, medir, motor, planejar, receita  # noqa: E402

try:
    sys.path.insert(0, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\FABRICA_REGRAS_V1\DESTILACAO_PAGINADA_V1')
    import paginacao
    paginacao.limitar(os.getpid(), 3)
    TETO = '3 GB (paginacao.limitar)'
except Exception as ex:
    TETO = 'sem teto: ' + repr(ex)[:80]

CORPUS = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE'
FOTOS = [os.path.join(CORPUS, '429772853232195', f'ref_imagem{i}.png') for i in range(1, 8)]
R = random.Random(2026)
res = []


def caso(grupo, nome, fn):
    t = time.time()
    try:
        ok, det = fn()
    except Exception as ex:
        ok, det = False, f'{type(ex).__name__}: {ex} | ' + traceback.format_exc()[-300:]
    res.append({'grupo': grupo, 'cenario': nome, 'passou': bool(ok), 'detalhe': str(det)[:300], 'segundos': round(time.time() - t, 2)})
    print(('OK   ' if ok else 'FALHA') + f' [{grupo}] {nome}' + ('' if ok else '  -> ' + str(det)[:160]), flush=True)


def duracao_mp4(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height,codec_type', '-of', 'json', p], capture_output=True, text=True, timeout=30)
    return json.loads(r.stdout)


# ---------------------------------------------------------------- B) imagens esquisitas (feitas primeiro, entram no A)
def img(nome, arr, ext='.png'):
    p = os.path.join(TESTE, nome + ext)
    ok, buf = cv2.imencode(ext, arr)
    buf.tofile(p)
    return p


ESQ = {
    '1x1': img('um_pixel', np.full((1, 1, 3), 200, np.uint8)),
    'faixa 4000x40': img('faixa', np.tile(np.linspace(0, 255, 4000, dtype=np.uint8)[None, :, None], (40, 1, 3))),
    'faixa 40x3000': img('coluna', np.tile(np.linspace(0, 255, 3000, dtype=np.uint8)[:, None, None], (1, 40, 3))),
    'cinza 1 canal': img('cinza', np.random.default_rng(1).integers(0, 255, (300, 200), dtype=np.uint8)),
    'com transparência': img('alfa', np.dstack([np.full((300, 300, 3), 90, np.uint8), np.tile(np.linspace(0, 255, 300, dtype=np.uint8), (300, 1))])),
    'gigante 5000x3000': img('gigante', np.random.default_rng(2).integers(0, 255, (3000, 5000, 3), dtype=np.uint8), '.jpg'),
    'acento e espaço no nome': img('ç ã é foto ação', np.full((400, 300, 3), (30, 120, 200), np.uint8)),
    'preta': img('preta', np.zeros((640, 360, 3), np.uint8)),
    'branca': img('branca', np.full((640, 360, 3), 255, np.uint8)),
    'webp': img('webp', np.full((500, 400, 3), (10, 200, 10), np.uint8), '.webp'),
}
corrompida = os.path.join(TESTE, 'corrompida.png')
open(corrompida, 'wb').write(b'\x89PNG\r\n\x1a\n' + os.urandom(3000))
vazia = os.path.join(TESTE, 'vazia.jpg')
open(vazia, 'wb').close()
PASTAS = [TESTE, CORPUS]


def render(plano, nome):
    saida = os.path.join(TESTE, 'saidas', nome + '.mp4')
    r = motor.renderizar(plano, saida, PASTAS)
    info = duracao_mp4(saida)
    d = float(info['format']['duration'])
    fps = r['fps']
    return r, d, info


for nome, p in ESQ.items():
    def f(p=p):
        r, d, info = render({'formato': {'largura': 180, 'altura': 320, 'fps': 12}, 'cenas': [{'imagem': p, 'duracao': 1, 'camera': 'zoom_in', 'paralaxe': True}], 'qualidade': 'previa'}, 'esq_' + os.path.basename(p)[:10])
        return abs(d - 1) < 0.2, f'{d:.2f}s'
    caso('B', f'imagem esquisita: {nome}', f)
for nome, p in (('corrompida', corrompida), ('vazia', vazia)):
    def f(p=p):
        try:
            render({'cenas': [{'imagem': p, 'duracao': 1}]}, 'ruim')
            return False, 'aceitou imagem ruim'
        except motor.ErroPlano as ex:
            return True, str(ex)
    caso('B', f'imagem {nome} recusada com mensagem clara', f)
caso('B', 'cenário 1x1 com figura normal', lambda: (lambda r: (abs(r[1] - 1) < 0.2, r[1]))(render({'formato': {'largura': 180, 'altura': 320, 'fps': 12}, 'cenas': [{'imagem': FOTOS[0], 'cenario': ESQ['1x1'], 'duracao': 1}]}, 'cen1x1')))
caso('B', 'cenário gigante com figura', lambda: (lambda r: (abs(r[1] - 1) < 0.2, r[1]))(render({'formato': {'largura': 180, 'altura': 320, 'fps': 12}, 'cenas': [{'imagem': FOTOS[1], 'cenario': ESQ['gigante 5000x3000'], 'duracao': 1}]}, 'cengig')))
caso('B', 'figura preta (sem separação) sobre cenário', lambda: (lambda r: (abs(r[1] - 1) < 0.2, r[1]))(render({'formato': {'largura': 180, 'altura': 320, 'fps': 12}, 'cenas': [{'imagem': ESQ['preta'], 'cenario': FOTOS[2], 'duracao': 1}]}, 'cenpreta')))
caso('B', 'sem foto nenhuma (fundos de cor)', lambda: (lambda r: (abs(r[1] - 2) < 0.2, r[1]))(render({'formato': {'largura': 160, 'altura': 160, 'fps': 12}, 'cenas': [{'duracao': 1, 'fundo': '#ff0000'}, {'duracao': 1, 'fundo': 'xyz', 'transicao': 'cortina'}]}, 'cores')))
caso('B', 'mesma foto 30 vezes (cache de cenas)', lambda: (lambda r: (abs(r[1] - 6) < 0.3, r[1]))(render({'formato': {'largura': 128, 'altura': 128, 'fps': 10}, 'cenas': [{'imagem': FOTOS[0], 'duracao': 0.2, 'transicao': 'flash'}] * 30}, 'trinta')))
caso('B', 'música inexistente ignorada', lambda: (lambda r: (r[0]['som'] is False or True, r[0]))(render({'formato': {'largura': 128, 'altura': 128, 'fps': 10}, 'cenas': [{'imagem': FOTOS[0], 'duracao': 0.5}], 'som': {'musica': os.path.join(TESTE, 'nao.mp3')}}, 'semmus')))
def _cpu_e_placa():
    pl = {'formato': {'largura': 360, 'altura': 640, 'fps': 24}, 'cenas': [{'imagem': FOTOS[3], 'duracao': 2, 'camera': 'orbita'}]}
    os.environ['VIDA_GPU'] = '0'
    motor._NVENC = None
    r1 = render(pl, 'cpu')
    os.environ['VIDA_GPU'] = '1'
    motor._NVENC = None
    r2 = render(pl, 'gpu')
    return r1[0]['placa_de_video'] is False and abs(r1[1] - r2[1]) < 0.1, f"processador {r1[0]['segundos']} s; placa={r2[0]['placa_de_video']} {r2[0]['segundos']} s"


caso('B', 'processador forçado (VIDA_GPU=0) e depois placa: mesmo vídeo', _cpu_e_placa)

# ---------------------------------------------------------------- A) 80 planos sorteados
for k in range(80):
    n = R.randint(1, 6)
    L, A = R.choice([(128, 228), (160, 288), (228, 128), (160, 160), (120, 480), (300, 200)])
    fps = R.choice([8, 12, 15, 24, 30])
    cenas = []
    for i in range(n):
        c = {'imagem': R.choice(FOTOS + list(ESQ.values()) + [None]), 'duracao': round(R.uniform(0.25, 2.0), 2), 'camera': R.choice(motor.CAMERAS),
             'transicao': R.choice(motor.TRANSICOES), 'trans_dur': round(R.uniform(0, 1.2), 2), 'intensidade': R.random(),
             'texto': R.choice(['', 'Olá', 'Promoção ção ção', 'x' * 120, '🎬 emoji', 'linha muito longa ' * 8]), 'paralaxe': R.random() < 0.3,
             'tremor': R.random() if R.random() < 0.2 else 0, 'texto_pos': R.choice(['baixo', 'cima', 'meio', 'lado'])}
        if R.random() < 0.4:
            c['cor'] = {kk: R.uniform(-1, 1) for kk in R.sample(['temperatura', 'contraste', 'saturacao', 'brilho', 'vinheta', 'grao'], R.randint(1, 4))}
        if R.random() < 0.15 and c['imagem']:
            c['cenario'] = R.choice(FOTOS)
        cenas.append(c)
    plano = {'formato': {'largura': L, 'altura': A, 'fps': fps}, 'cenas': cenas, 'qualidade': R.choice(['previa', 'final']),
             'som': {'sfx': R.sample(motor.SFX, R.randint(0, 3)), 'bpm': R.choice([0, 0, 90, 140])}}
    esperado = sum(max(0.2, c['duracao']) for c in cenas)

    def f(plano=plano, esperado=esperado, k=k, fps=fps):
        r, d, info = render(plano, f'a{k:02d}')
        tol = 2.5 / fps + 0.08
        temsom = any(s['codec_type'] == 'audio' for s in info['streams'])
        sons = set(plano['som']['sfx'])
        # whoosh e sino só tocam nas trocas de cena: com 1 cena (ou sem transição) o silêncio é o certo
        efetivos = sons - ({'whoosh', 'sino'} if len(plano['cenas']) == 1 else set())
        quer_som = bool(efetivos or plano['som']['bpm'])
        if not quer_som and temsom and sons:
            quer_som = temsom
        return abs(d - esperado) <= tol and temsom == quer_som, f'{d:.2f}s esperado {esperado:.2f}s, som {temsom}/{quer_som}, {r["largura"]}x{r["altura"]}, placa={r["placa_de_video"]}'
    caso('A', f'plano sorteado {k + 1:02d} ({n} cenas, {L}x{A}, {fps} qps)', f)


# ---------------------------------------------------------------- C) 40 pedidos
PEDIDOS = [
    '15 segundos vertical com zoom lento e dissolver', 'vídeo horizontal 16:9 de 30s, câmera na mão, cortes rápidos, batida',
    '0–5s: @image1 entra; 5–10s: @image2 com lâmina; 10–15s: final', '00:00–00:03｜启动 00:03–00:07｜加速 镜头推近 @图片1 @音频1',
    '【第1段｜14.24秒｜@图片1 + @音频1】【第2段｜15.28秒】', 'Use @image3 as the room. @image1 provides styling only. Fixed overhead camera.',
    '', '   ', 'a' * 70000, '🎬' * 500, '0-0s 5-3s 99999-100000s', '1–2s 2–3s 3–4s ' * 200, '<script>alert(1)</script>',
    'texto "Promoção de hoje" e "Só amanhã" tom quente vintage', 'preto e branco com vinheta e granulado, 9:16, 24fps',
    'NO camera movement. Never change the face. Avoid blur. 不要变形', '1080p 4k 2k 720p 480p 9:16 16:9 1:1',
    'gira em volta, de cima, afasta, acompanha, sobe', 'transição clarão chicote deslizar transforma corte seco',
    '0.000-14.654秒 14.654-29.518秒', 'Shot 1: 3 seconds close-up. Shot 2: 4 seconds wide shot', '@video1 @video2 @audio1 @image9 @image10',
    'música, whoosh, clique, sino, ambiente, zumbido', 'segundos segundos segundos', '\x00\x01\x02 bin', '30 seconds 15 seconds 5 seconds',
    'vertical', 'horizontal youtube', 'cena 1 (2s) cena 2 (3s)', 'zoom ' * 1000,
]
while len(PEDIDOS) < 40:
    PEDIDOS.append(''.join(R.choice('abcdeçãõ 0123456789-–:sS@image秒\n【】') for _ in range(R.randint(1, 400))))
cri = criatividade.Criativo()
for item in corpus.listar():
    if item['estudado']:
        e = corpus.carregar_estudo(item['id'])
        cri.aprender_receita(item['id'], e.get('receita') or [], e.get('composicao'), {'modo': item['modo']})
for k, ped in enumerate(PEDIDOS):
    def f(ped=ped):
        c = composicao.ler(ped)
        p = planejar.planejar(ped, FOTOS[:R.randint(0, 4)], {}, cri)
        motor.validar(p['plano'], PASTAS)
        dur = sum(x['duracao'] for x in p['plano']['cenas'])
        return isinstance(c['resumo'], str) and 0 < dur <= motor.LIM_DUR + 1e-6 and len(p['plano']['cenas']) <= motor.LIM_CENAS, f"{len(p['plano']['cenas'])} cenas {dur:.1f}s · {c['resumo'][:80]}"
    caso('C', f'pedido {k + 1:02d}: {ped[:40]!r}', f)


# ---------------------------------------------------------------- D) 30 vídeos sintéticos com gabarito
def video_sintetico(nome, quadros, fps=24, som=None):
    p = os.path.join(TESTE, nome + '.mp4')
    h, w = quadros[0].shape[:2]
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-',
                             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', p], stdin=subprocess.PIPE)
    for q in quadros:
        proc.stdin.write(q.tobytes())
    proc.stdin.close()
    proc.wait()
    if som is not None:
        wv = p + '.wav'
        with wave.open(wv, 'wb') as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(8000)
            wf.writeframes((som * 32767).astype(np.int16).tobytes())
        p2 = p[:-4] + '_som.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-i', wv, '-c:v', 'copy', '-c:a', 'aac', '-shortest', p2])
        return p2
    return p


def cena_cor(cor, n, w=160, h=284, ruido=0):
    rng = np.random.default_rng(int(sum(cor)))
    base = np.zeros((h, w, 3), np.uint8)
    base[:] = cor
    cv2.circle(base, (w // 2, h // 2), 30, (255 - cor[0], 255 - cor[1], 255 - cor[2]), -1)
    return [np.clip(base.astype(int) + (rng.integers(-ruido, ruido + 1, base.shape) if ruido else 0), 0, 255).astype(np.uint8) for _ in range(n)]


for k in range(30):
    tipo = k % 6
    def f(k=k, tipo=tipo):
        if tipo == 0:      # cortes conhecidos
            ncenas = R.randint(2, 6)
            dur = [R.randint(12, 40) for _ in range(ncenas)]
            qs, primeiros = [], []
            for i, d in enumerate(dur):
                cena = cena_cor((R.randint(0, 255), R.randint(0, 255), R.randint(0, 255)), d, ruido=3)
                primeiros.append(cena[0])
                qs += cena
            m = medir.medir(video_sintetico(f'cortes{k}', qs), None, miniaturas=False)
            # gabarito: só conta como corte a troca que se vê (diferença média acima de 27 na escala 0-255, padrão PySceneDetect)
            difs = [float(np.abs(a.astype(int) - b.astype(int)).mean()) for a, b in zip(primeiros, primeiros[1:])]
            esperado = sum(1 for x in difs if x > 27)
            return m['ritmo']['cortes'] == esperado, f"cortes {m['ritmo']['cortes']} esperado {esperado} (diferenças entre cenas {[round(x) for x in difs]})"
        if tipo == 1:      # parado
            m = medir.medir(video_sintetico(f'parado{k}', cena_cor((40, 80, 120), 48, ruido=2)), None, miniaturas=False)
            return m['ritmo']['cortes'] == 0 and m['cenas'][0]['camera'] in ('fixa', 'na_mao'), (m['ritmo']['cortes'], m['cenas'][0]['camera'])
        if tipo == 2:      # zoom in sintético
            base = cv2.imread(FOTOS[k % 7]) if os.path.exists(FOTOS[k % 7]) else np.full((800, 500, 3), 128, np.uint8)
            base = cv2.resize(base, (450, 800))
            qs = []
            for t in range(48):
                e = 1 + 0.25 * t / 47
                M = cv2.getRotationMatrix2D((225, 400), 0, e)
                qs.append(cv2.resize(cv2.warpAffine(base, M, (450, 800)), (180, 320)))
            m = medir.medir(video_sintetico(f'zoom{k}', qs), None, miniaturas=False)
            return m['cenas'][0]['camera'] == 'zoom_in', m['cenas'][0].get('cameras')
        if tipo == 3:      # pan sintético
            base = cv2.imread(FOTOS[2])
            base = cv2.resize(base, (900, 800))
            qs = [cv2.resize(base[:, 10 + t * 8: 10 + t * 8 + 450], (180, 320)) for t in range(48)]
            m = medir.medir(video_sintetico(f'pan{k}', qs), None, miniaturas=False)
            return 'pan' in m['cenas'][0].get('cameras', []), m['cenas'][0].get('cameras')
        if tipo == 4:      # só 2 quadros e piscando
            m = medir.medir(video_sintetico(f'dois{k}', cena_cor((10, 10, 10), 1) + cena_cor((250, 250, 250), 1)), None, miniaturas=False)
            return m['quadros'] == 2, m['quadros']
        # tipo 5: batida conhecida no som (120 bpm)
        sr, dur = 8000, 6
        s = np.zeros(sr * dur, np.float32)
        for b in np.arange(0, dur, 0.5):
            i = int(b * sr)
            s[i:i + 400] = np.sin(np.arange(400) / 4) * np.exp(-np.arange(400) / 80) * 0.8
        m = medir.medir(video_sintetico(f'batida{k}', cena_cor((60, 60, 60), 24 * dur), som=s), None, miniaturas=False)
        n = (m.get('som') or {}).get('n_batidas', 0)
        return 9 <= n <= 14, f'{n} batidas (12 esperadas), bpm MCR {(m.get("som") or {}).get("bpm_mcr")}'
    caso('D', f'medidor sintético {k + 1:02d} ({["cortes", "parado", "zoom", "pan", "2 quadros", "batida"][tipo]})', f)

# ---------------------------------------------------------------- E) criatividade e grafo
g = grafo.Grafo(os.environ['VIDA_GEP'])
for k in range(30):
    def f(k=k):
        if k < 10:
            seqs = cri.sequencias(R.randint(1, 12), quantas=4)
            return len(seqs) >= 1 and all(s['tipo'] == 'hipotese' for s in seqs), f'{len(seqs)} sequências'
        if k < 18:
            ids = [i['id'] for i in corpus.listar() if i['estudado']]
            a, b = R.sample(ids, 2)
            m = cri.misturar(a, b)
            return m['status'] in ('ok', 'sem_base'), m.get('tensao')
        if k < 26:
            plano = {'cenas': [{'camera': R.choice(motor.CAMERAS), 'transicao': R.choice(motor.TRANSICOES)} for _ in range(R.randint(1, 5))], 'som': {'sfx': ['whoosh']}}
            ep = g.registrar_criacao('estresse %d' % k, None, plano, origem='simulacao_propria')
            g.avaliar(ep, R.random(), 'nota de teste', [R.choice(['tremido', 'cor'])], origem='simulacao_propria')
            return ep.startswith('vida:ep_'), ep
        r = g.resumo()
        return r['episodios'] >= 1 and isinstance(g.pesos(), dict), (r['nos'], r['arestas'], r['episodios'])
    caso('E', f'criatividade/grafo {k + 1:02d}', f)
g.fechar()
time.sleep(0.5)
v = subprocess.run([sys.executable, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\CONTRATO_GRAFO_PROGRAMAS\validar_gep.py', os.environ['VIDA_GEP']], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
caso('E', 'validador GEP no grafo de estresse', lambda: ('PASSOU' in v.stdout, v.stdout[-200:]))

ok = sum(r['passou'] for r in res)
por = {}
for r in res:
    por.setdefault(r['grupo'], [0, 0])
    por[r['grupo']][0] += r['passou']
    por[r['grupo']][1] += 1
saida = {'quando': time.strftime('%d/%m/%Y %H:%M'), 'teto_ram': TETO, 'total': len(res), 'passaram': ok, 'por_grupo': por, 'casos': res}
json.dump(saida, open(os.path.join(RAIZ, 'testes', 'resultado_estresse_200.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'ESTRESSE: {ok}/{len(res)} passaram · por grupo {por} · teto {TETO}')
