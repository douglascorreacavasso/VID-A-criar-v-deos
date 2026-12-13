# -*- coding: utf-8 -*-
"""Leitor de pedido de vídeo -> composição (Claude, 16/11/2026, infraestrutura; o vocabulário cresce pelo grafo com o uso).

Lê um pedido em português, inglês ou chinês (como os do feed do PixVerse) e devolve a COMPOSIÇÃO:
formato, linha do tempo em trechos, papel de cada referência (@image1 = rosto, @image2 = roupa, @video1 = movimento...),
câmera, transições, som e proibições. Só regras e contagem: nenhum modelo de linguagem.
"""
import re
import unicodedata

NUM = r'(\d+(?:[.,]\d+)?)'
SEP = r'\s*(?:–|-|—|~|to|a|até|到|至)\s*'
UNI = r'\s*(?:s\b|sec\b|secs\b|seconds?\b|segundos?\b|seg\b|秒)'
RE_TEMPO = re.compile(NUM + r'\s*(?:s|秒)?' + SEP + NUM + UNI, re.I)
RE_REF = re.compile(r'@(image|img|imagem|video|vídeo|audio|áudio|图片|图像|视频|音频)\s*(\d+)', re.I)
RE_MMSS = re.compile(r'(\d{1,2})[:：](\d{2})(?:[.,](\d+))?' + SEP + r'(\d{1,2})[:：](\d{2})(?:[.,](\d+))?')
RE_SEGDUR = re.compile(r'(?:第\s*(\d+)\s*段|segment\s*(\d+)|shot\s*(\d+)|cena\s*(\d+))[^\n]{0,12}?[｜|:：(（\s]+' + NUM + UNI, re.I)
RE_SECAO = re.compile(r'^\s*(?:【([^】]{2,40})】|([A-Z][A-Z0-9 ,&’\'/—-]{5,60})(?::|$|—))', re.M)

# vocabulário: termo -> peça canônica (EN, PT, ZH). Ordem importa: o mais longo primeiro na busca.
CAMERA = {
    'zoom_in': ['push-in', 'push in', 'dolly in', 'dolly-in', 'zoom in', 'zooms in', 'slow push', 'moves closer', 'aproxima', 'zoom para dentro', 'zoom lento', '推近', '推镜', '逐渐逼近', '镜头推进'],
    'zoom_out': ['pull back', 'pulls back', 'dolly out', 'zoom out', 'pull-out', 'afasta', 'zoom para fora', '拉远', '拉镜', '后拉'],
    'pan': ['pan left', 'pan right', 'camera pans', 'panning', 'panorâmica', '摇镜', '横摇'],
    'tilt': ['tilt up', 'tilt down', 'camera tilts', 'camera tilt', 'câmera inclina', '俯仰', '上摇', '下摇'],
    'orbita': ['orbit', 'orbits', 'arc shot', 'circles around', '360', 'gira em volta', '环绕', '绕拍'],
    'travelling': ['tracking', 'tracks', 'follows', 'follow shot', 'trailing', 'acompanha', 'segue', '跟拍', '跟随'],
    'fixa': ['static camera', 'fixed camera', 'locked-off', 'locked off', 'no camera movement', 'camera remains still', 'tripod', 'câmera parada', 'câmera fixa', 'sem movimento de câmera', '固定机位', '固定镜头'],
    'na_mao': ['handheld', 'hand-held', 'shaky', 'na mão', 'tremida', '手持'],
    'fpv': ['fpv', 'drone dive', '穿越机'],
    'aerea': ['aerial', 'drone', 'overhead', 'top-down', 'bird', '90-degree overhead', 'vista de cima', 'aérea', '俯拍', '航拍', '鸟瞰'],
    'close': ['close-up', 'close up', 'closeup', 'extreme close', 'macro', 'primeiro plano', 'close de', '特写', '近景'],
    'plano_geral': ['wide shot', 'establishing', 'full shot', 'long shot', 'plano geral', 'plano aberto', '全景', '远景'],
    'plano_medio': ['medium shot', 'mid shot', 'three-quarter', 'plano médio', '中景'],
    'primeira_pessoa': ['first-person', 'first person', 'pov', 'scope view', 'primeira pessoa', '第一人称', '主观'],
    'camera_lenta': ['slow motion', 'slow-motion', 'slowmo', 'câmera lenta', '慢动作', '升格'],
}
TRANSICAO = {
    'corte': ['hard cut', 'cut to', 'cuts to', 'snap back', 'corte seco', 'corta para', '硬切', '切到'],
    'dissolver': ['dissolve', 'crossfade', 'cross-fade', 'blend into', 'dissolver', 'fusão', '叠化', '溶解'],
    'fade_preto': ['fade to black', 'fade from black', 'fade out', 'fade in', 'escurece', 'fade para preto', '淡出', '淡入', '黑场'],
    'flash': ['flash', 'white flash', 'clarão', '闪白'],
    'cortina': ['blade completely hides', 'passing fan blade', 'wipe', 'hides the transition', 'conceals', 'concealed', 'passa na frente', 'cortina', '遮挡转场', '划过'],
    'giro': ['whip', 'spin transition', 'swish', 'chicote', '甩镜'],
    'continua': ['seamless', 'continuous', 'one take', 'single take', 'no cuts', 'plano-sequência', 'sem cortes', '一镜到底'],
    'match_cut': ['match cut', 'match-cut', 'morph', 'transforms into', 'transformation', 'transforma', '变身', '变形'],
}
SOM = {
    'musica': ['music', 'soundtrack', 'song', 'beat', 'música', 'trilha', '音乐', '歌曲', '鼓点'],
    'dialogo': ['dialogue', 'says', 'shouts', 'speaks', 'voice', 'fala', 'diz', 'grita', '台词', '对白', '说'],
    'sfx': ['click', 'whoosh', 'footsteps', 'siren', 'engine', 'gunfire', 'glass', 'fan sound', 'clique', 'passos', 'motor', 'vento', '音效', '脚步', '引擎'],
    'silencio': ['no dialogue', 'no music', 'no background music', 'sem música', 'sem fala', '无音乐', '无对白'],
    'labial': ['lip sync', 'lip-sync', 'lip-sync', 'mouth', 'sincronia labial', '口型'],
}
ESTILO = {
    'cinema': ['cinematic', 'film', 'movie', 'cinematográfico', 'filme', '电影'],
    'jogo': ['game', 'gameplay', 'hud', 'jogo', '游戏'],
    'anime': ['anime', 'cartoon', 'animation', 'desenho', 'animação', '动画', '动漫'],
    '3d': ['3d', 'cgi', 'render', 'pixar', 'blender', '三维'],
    'clipe': ['music video', ' mv', 'clipe', 'videoclipe', '演唱'],
    'anuncio': ['commercial', 'advert', 'product shot', 'anúncio', 'propaganda', '广告'],
    'realista': ['photoreal', 'realistic', 'real footage', 'live-action', 'realista', '真人', '实拍', '写实'],
    'retro': ['vintage', 'retro', 'y2k', '50s', 'vhs', 'antigo', '复古'],
    'terror': ['horror', 'gothic', 'halloween', 'creepy', 'terror', 'gótico', '恐怖'],
}
PAPEIS = {
    'identidade': ['identity', 'face', 'protagonist', 'character', 'the woman', 'the man', 'person', 'subject', 'singer', 'model', 'rosto', 'identidade', 'personagem', 'protagonista', '人物', '主角', '身份', '五官', '歌手'],
    'estilo': ['styling', 'outfit', 'costume', 'look', 'wardrobe', 'wig', 'makeup', 'clothes', 'roupa', 'figurino', 'maquiagem', '服装', '造型', '妆容'],
    'cenario': ['room', 'background', 'location', 'environment', 'setting', 'scene', 'world', 'cenário', 'fundo', 'lugar', 'sala', '场景', '背景', '环境'],
    'objeto': ['product', 'car', 'vehicle', 'object', 'item', 'logo', 'produto', 'carro', 'objeto', '产品', '车'],
    'movimento': ['motion', 'movement', 'actions', 'mimic', 'timing', 'choreography', 'dance', 'replace', 'movimento', 'ações', 'imita', 'dança', '动作', '模仿', '舞蹈'],
    'primeiro_quadro': ['first frame', 'opening frame', 'start frame', 'primeiro quadro', '首帧'],
    'ultimo_quadro': ['last frame', 'final frame', 'end frame', 'último quadro', '尾帧'],
    'musica': ['music', 'track', 'song', 'música', '音乐', '音轨'],
}
NEG = re.compile(r'(?:^|(?<=[.\n;]))\s*((?:no|never|avoid|do not|don\'t|without|sem|nunca|evite|não|不要|避免|禁止|不能|无)\b[^.\n]{3,240})', re.I)


def _norm(s):
    return unicodedata.normalize('NFKC', str(s or '')).replace(' ', ' ')


def _achar(texto, dic):
    t = ' ' + texto.lower() + ' '
    achados = {}
    for chave, termos in dic.items():
        for termo in sorted(termos, key=len, reverse=True):
            if termo.lower() in t:
                achados[chave] = achados.get(chave, 0) + t.count(termo.lower())
    return achados


def _num(s):
    return float(str(s).replace(',', '.'))


def _ref_nome(m):
    tipo = m.group(1).lower()
    tipo = 'image' if tipo in ('img', 'imagem', '图片', '图像') else 'video' if tipo in ('vídeo', '视频') else 'audio' if tipo in ('áudio', '音频') else tipo
    return f'@{tipo}{int(m.group(2))}'


def formato(texto):
    t = texto.lower()
    out = {}
    m = re.search(r'\b(9:16|16:9|1:1|4:3|3:4|21:9|2:3|3:2)\b', t)
    if m:
        out['proporcao'] = m.group(1)
    elif any(w in t for w in ('vertical', 'vertic', '竖屏', 'reels', 'stories', 'tiktok')):
        out['proporcao'] = '9:16'
    elif any(w in t for w in ('horizontal', 'widescreen', '横屏', 'youtube')):
        out['proporcao'] = '16:9'
    m = re.search(r'\b(360|480|540|720|1080|1440|2160)\s*p\b|\b(4k|2k)\b', t)
    if m:
        out['resolucao'] = (m.group(1) + 'p') if m.group(1) else m.group(2)
    m = re.search(r'(\d{1,3})\s*[- ]?(?:second|seconds|sec|s\b|segundos|seg\b|秒)', t)
    if m and 1 <= int(m.group(1)) <= 300:
        out['duracao_s'] = int(m.group(1))
    m = re.search(r'(\d{2})\s*(?:fps|qps|quadros por segundo)', t)
    if m:
        out['fps'] = int(m.group(1))
    return out


def trechos(texto):
    """divide pela linha do tempo ('0–5s', '0.0–1.6s', '0-3 seconds', '3–6 秒'). Cada trecho vai até a próxima marca."""
    marcas = []
    for m in RE_TEMPO.finditer(texto):
        a, b = _num(m.group(1)), _num(m.group(2))
        if b > a and b <= 600:
            marcas.append((m.start(), m.end(), a, b))
    for m in RE_MMSS.finditer(texto):
        a = int(m.group(1)) * 60 + int(m.group(2)) + (float('0.' + m.group(3)) if m.group(3) else 0)
        b = int(m.group(4)) * 60 + int(m.group(5)) + (float('0.' + m.group(6)) if m.group(6) else 0)
        if b > a and b <= 600 and not any(x[0] <= m.start() < x[1] for x in marcas):
            marcas.append((m.start(), m.end(), a, b))
    if not marcas:                       # '【第1段｜14.24秒' : só a duração de cada parte -> soma
        acc = 0.0
        for m in RE_SEGDUR.finditer(texto):
            d = _num(m.group(5))
            if 0 < d <= 300:
                marcas.append((m.start(), m.end(), acc, round(acc + d, 3)))
                acc = round(acc + d, 3)
    marcas.sort()
    out = []
    for i, mm in enumerate(marcas):
        m = type('M', (), {'start': lambda self, v=mm[0]: v, 'end': lambda self, v=mm[1]: v})()
        a_b = (mm[2], mm[3])
        fim = marcas[i + 1][0] if i + 1 < len(marcas) else len(texto)
        corpo = texto[m.end():fim].strip(' \n:—-–')
        # o trecho acaba antes de uma seção nova em maiúsculas (ex.: "SOUND AND CONTINUITY")
        sec = RE_SECAO.search(corpo, 20)
        if sec and i + 1 == len(marcas):
            corpo = corpo[:sec.start()]
        titulo = ''
        prim = corpo.split('\n', 1)[0]
        if len(prim) < 60 and prim.upper() == prim and re.search(r'[A-Z]', prim):
            titulo = prim.strip(' —-')
        refs = sorted({_ref_nome(r) for r in RE_REF.finditer(corpo + ' ' + texto[max(0, m.start() - 2):m.end() + 40])})
        out.append({
            't0': a_b[0], 't1': a_b[1], 'titulo': titulo, 'refs': refs,
            'camera': sorted(_achar(corpo, CAMERA)), 'transicao': sorted(_achar(corpo, TRANSICAO)),
            'som': sorted(_achar(corpo, SOM)), 'texto': corpo[:600],
        })
    return out


def referencias(texto):
    refs = {}
    for m in RE_REF.finditer(texto):
        nome = _ref_nome(m)
        r = refs.setdefault(nome, {'tipo': nome[1:].rstrip('0123456789'), 'mencoes': 0, 'papeis': {}})
        r['mencoes'] += 1
        ini = max(texto.rfind('.', 0, m.start()), texto.rfind('\n', 0, m.start()), texto.rfind('。', 0, m.start()), m.start() - 160)
        fins = [x for x in (texto.find('.', m.end()), texto.find('\n', m.end()), texto.find('。', m.end())) if x != -1]
        fim = min(fins + [m.end() + 160])
        frase = texto[ini + 1:fim]
        outras = len(RE_REF.findall(frase))
        peso = 3 if outras <= 1 else 1           # frase só sobre esta referência vale mais
        for p, n in _achar(frase, PAPEIS).items():
            r['papeis'][p] = r['papeis'].get(p, 0) + n * peso
        dep = texto[m.end():m.end() + 70].lower()
        mm = re.match(r"\s*(?:as|como|作为|为)\s+(?:the|a|an|o|a|um|uma)?\s*((?:[\w'’-]+\s*){1,5})", dep)
        if mm:
            for p, n in _achar(mm.group(1), PAPEIS).items():
                r['papeis'][p] = r['papeis'].get(p, 0) + 10 * n
    # precedência (agentes críticos 17/11): "@a, @b ... provide styling only" é roupa, e quem abre um trecho de tempo também
    for m in re.finditer(r'((?:@image\d+[\s,]*(?:and\s+|e\s+)?)+)\s*(?:provide|provides|fornecem|são)\s+(?:styling|estilo)', texto, re.I):
        for rn in re.findall(r'@image\d+', m.group(1), re.I):
            rn = '@image' + re.sub(r'\D', '', rn)
            if rn in refs:
                refs[rn]['papeis']['estilo'] = refs[rn]['papeis'].get('estilo', 0) + 50
    for m in RE_TEMPO.finditer(texto):
        seg = texto[m.end():m.end() + 12]
        r1 = RE_REF.search(seg)
        if r1:
            rn = _ref_nome(r1)
            if rn in refs:
                refs[rn]['papeis']['estilo'] = refs[rn]['papeis'].get('estilo', 0) + 20
    for nome, r in refs.items():
        pap = r['papeis']
        if r['tipo'] == 'audio':
            r['papel'] = 'musica'
        elif r['tipo'] == 'video':
            r['papel'] = 'movimento'
        elif pap:
            r['papel'] = max(pap.items(), key=lambda kv: (kv[1], kv[0] == 'identidade'))[0]
        else:
            r['papel'] = 'referencia'
    return dict(sorted(refs.items(), key=lambda kv: (kv[1]['tipo'], int(re.sub(r'\D', '', kv[0]) or 0))))


def secoes(texto):
    out = []
    for m in RE_SECAO.finditer(texto):
        s = (m.group(1) or m.group(2) or '').strip(' :—-')
        if s and not RE_TEMPO.search(s) and s not in out:
            out.append(s)
    return out[:30]


def negativos(texto):
    out = []
    for m in NEG.finditer(texto):
        s = m.group(1).strip()
        if s not in out:
            out.append(s[:240])
    return out[:20]


def idioma(texto):
    han = len(re.findall(r'[一-鿿]', texto))
    if han > 30:
        return 'zh'
    t = ' ' + texto.lower() + ' '
    pt = sum(t.count(w) for w in (' que ', ' com ', ' não ', ' uma ', ' para ', 'ção', ' os ', ' segundos'))
    en = sum(t.count(w) for w in (' the ', ' and ', ' with ', ' of ', ' her ', ' his ', ' seconds'))
    return 'pt' if pt > en else 'en'


def ler(pedido):
    """pedido (texto) -> composição (dict)."""
    texto = _norm(pedido)[:60000]
    comp = {
        'idioma': idioma(texto), 'tamanho': len(texto), 'formato': formato(texto), 'referencias': referencias(texto),
        'trechos': trechos(texto), 'secoes': secoes(texto),
        'camera': _achar(texto, CAMERA), 'transicao': _achar(texto, TRANSICAO), 'som': _achar(texto, SOM),
        'estilo': _achar(texto, ESTILO), 'negativos': negativos(texto),
    }
    if comp['trechos']:
        fim = round(max(t['t1'] for t in comp['trechos']))
        if fim > comp['formato'].get('duracao_s', 0):
            comp['formato']['duracao_s'] = fim
    comp['resumo'] = resumo(comp)
    return comp


NOMES = {'zoom_in': 'aproximar', 'zoom_out': 'afastar', 'pan': 'panorâmica', 'tilt': 'inclinar', 'orbita': 'girar em volta',
         'travelling': 'acompanhar', 'fixa': 'câmera parada', 'na_mao': 'câmera na mão', 'fpv': 'drone FPV', 'aerea': 'vista de cima',
         'close': 'close', 'plano_geral': 'plano geral', 'plano_medio': 'plano médio', 'primeira_pessoa': 'primeira pessoa',
         'camera_lenta': 'câmera lenta', 'corte': 'corte seco', 'dissolver': 'dissolver', 'fade_preto': 'passar pelo preto',
         'flash': 'clarão', 'cortina': 'algo passa na frente e esconde a troca', 'giro': 'chicote', 'continua': 'sem cortes',
         'match_cut': 'transformação', 'identidade': 'rosto/identidade', 'estilo': 'roupa/estilo', 'cenario': 'cenário',
         'objeto': 'objeto', 'movimento': 'movimento', 'musica': 'música', 'referencia': 'referência',
         'primeiro_quadro': 'primeiro quadro', 'ultimo_quadro': 'último quadro'}


def resumo(comp):
    f = comp['formato']
    partes = []
    if f:
        partes.append('Formato: ' + ', '.join(f'{k} {v}' for k, v in f.items()))
    if comp['referencias']:
        partes.append('Referências: ' + '; '.join(f"{k} = {NOMES.get(r['papel'], r['papel'])}" for k, r in comp['referencias'].items()))
    if comp['trechos']:
        partes.append(f"Linha do tempo em {len(comp['trechos'])} trechos: " + ' | '.join(
            f"{t['t0']:g}–{t['t1']:g}s {('[' + ','.join(t['refs']) + ']') if t['refs'] else ''} {', '.join(NOMES.get(c, c) for c in t['camera'][:3])}".strip()
            for t in comp['trechos'][:12]))
    cam = sorted(comp['camera'].items(), key=lambda kv: -kv[1])[:5]
    if cam:
        partes.append('Câmera: ' + ', '.join(NOMES.get(k, k) for k, _ in cam))
    tr = sorted(comp['transicao'].items(), key=lambda kv: -kv[1])[:4]
    if tr:
        partes.append('Transições: ' + ', '.join(NOMES.get(k, k) for k, _ in tr))
    if comp['som']:
        partes.append('Som: ' + ', '.join(sorted(comp['som'])))
    if comp['negativos']:
        partes.append(f"{len(comp['negativos'])} proibições (ex.: {comp['negativos'][0][:90]})")
    return '. '.join(partes) + ('.' if partes else 'Pedido sem estrutura reconhecida.')
