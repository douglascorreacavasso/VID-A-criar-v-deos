# -*- coding: utf-8 -*-
"""Banca de críticos (Claude, 17/11/2026, infraestrutura) — pedido do doug: "vários agentes tacando pau, criticando,
e o programa retestando e refazendo até ninguém ter mais nada para reclamar".

Motor GENÉRICO (serve para qualquer programa): Banca([Critico(...)]).julgar(saida, alvo, contexto) devolve a nota de cada
crítico (0 a 1), a frase de crítica (em português, direta) e a nota da banca (média e a PIOR nota: ninguém pode estar
reclamando muito). Os críticos são programas medidos, sem modelo de fora; o vídeo do PixVerse entra só como ALVO.

Críticos de vídeo (20): tempo das trocas, número de cortes, duração, câmera, quantidade de movimento, movimento da figura
(não só da câmera), silhueta parecida com a do alvo, posição e tamanho da figura, aparência quadro a quadro (SSIM e
CIEDE2000 da régua do CIS), paleta, brilho, contraste, nitidez, borda preta, transição brusca, tremor, figura deformada,
halo do recorte, som e identidade constante.
"""
import importlib.util
import math
import os

import cv2
import numpy as np

CIS = r'C:\Users\Douglas\Downloads\CIS - Clone Imagem Site\avaliar.py'
_regua = None


def regua_cis():
    """a régua objetiva do CIS (SSIM, CIEDE2000, pixels iguais). Lida da fonte; sem ela, cai nas versões locais."""
    global _regua
    if _regua is None:
        try:
            spec = importlib.util.spec_from_file_location('cis_avaliar', CIS)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _regua = mod
        except Exception:
            _regua = False
    return _regua or None


def ssim(a, b):
    r = regua_cis()
    ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    if r is not None:
        return float(np.clip(r._ssim_mapa(ga, gb).mean(), 0, 1))
    return float(np.clip(1 - np.abs(ga.astype(float) - gb.astype(float)).mean() / 128, 0, 1))


def delta_e(a, b):
    r = regua_cis()
    if r is not None:
        try:
            return float(np.mean(r.ciede2000(r._lab(a), r._lab(b))))
        except Exception:
            pass
    la, lb = cv2.cvtColor(a, cv2.COLOR_BGR2LAB).astype(float), cv2.cvtColor(b, cv2.COLOR_BGR2LAB).astype(float)
    return float(np.linalg.norm(la - lb, axis=2).mean() / 2.55)


class Critico:
    def __init__(self, nome, fn, peso=1.0):
        self.nome, self.fn, self.peso = nome, fn, peso

    def julgar(self, s, a, ctx):
        try:
            nota, frase = self.fn(s, a, ctx)
            return max(0.0, min(1.0, float(nota))), frase
        except Exception as ex:
            return 0.0, f'quebrou ao julgar: {type(ex).__name__}: {ex}'[:160]


class Banca:
    def __init__(self, criticos):
        self.criticos = criticos

    def calibrar(self, alvo, ctx_alvo=None, limite=0.95):
        """o alvo contra ele mesmo tem de dar perto de 1 em todo crítico. Quem não der é régua quebrada para este alvo:
        fica com peso 0 (e aparece no relatório). Devolve {critico: nota de si mesmo}."""
        ctx = dict(ctx_alvo or {})
        ctx.setdefault('trocas_saida_s', ctx.get('trocas_alvo_s'))
        ctx.setdefault('cortes_saida', ctx.get('cortes_alvo'))
        ctx.setdefault('som_saida', ctx.get('som_alvo'))
        self.teto, self.quebrados = {}, []
        for c in self.criticos:
            n, f = c.julgar(alvo, alvo, ctx)
            self.teto[c.nome] = round(n, 4)
            if n < limite:
                self.quebrados.append({'critico': c.nome, 'nota_de_si_mesmo': round(n, 4), 'frase': f})
        return self.teto

    def julgar(self, saida, alvo, contexto=None):
        ctx = contexto or {}
        res = []
        teto = getattr(self, 'teto', {})
        zerados = set(ctx.get('pesos_zero') or [])
        for c in self.criticos:
            n, f = c.julgar(saida, alvo, ctx)
            peso = c.peso
            if c.nome in zerados or (teto and teto.get(c.nome, 1) < 0.95):
                peso = 0.0                         # régua quebrada para este alvo, ou crítico sem sentido aqui
            res.append({'critico': c.nome, 'nota': round(n, 4), 'critica': f, 'peso': peso})
        pt = sum(r['peso'] for r in res) or 1
        media = sum(r['nota'] * r['peso'] for r in res) / pt
        validos = [r for r in res if r['peso'] > 0]
        pior = min(validos, key=lambda r: r['nota']) if validos else None
        # nota da banca: média puxada pela pior (um crítico muito insatisfeito derruba)
        nota = 0.7 * media + 0.3 * (pior['nota'] if pior else 0)
        return {'nota': round(nota, 4), 'media': round(media, 4), 'pior': pior,
                'criticas': sorted(res, key=lambda r: (r['peso'] == 0, r['nota']))}


# ------------------------------------------------------------------ leitura de vídeo para a banca
def ler_video(caminho, n=24, lado=192):
    """n quadros espaçados + séries por quadro (diferença, brilho) + figura (máscara por diferença com a mediana)."""
    cap = cv2.VideoCapture(caminho)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    todos = []
    while True:
        ok, q = cap.read()
        if not ok:
            break
        h, w = q.shape[:2]
        e = lado / max(h, w)
        todos.append(cv2.resize(q, (max(8, int(w * e)), max(8, int(h * e))), interpolation=cv2.INTER_AREA))
        if len(todos) > 3600:
            break
    cap.release()
    if len(todos) < 2:
        raise ValueError('vídeo vazio')
    idx = np.linspace(0, len(todos) - 1, n).astype(int)
    amostra = [todos[i] for i in idx]
    g = [cv2.cvtColor(q, cv2.COLOR_BGR2GRAY).astype(np.int16) for q in todos]
    dif = np.array([0.0] + [float(np.abs(a - b).mean()) for a, b in zip(g, g[1:])])
    fundo = np.median(np.stack(todos[::max(1, len(todos) // 30)]), axis=0).astype(np.int16)
    mascaras = [((np.abs(q.astype(np.int16) - fundo).max(axis=2) > 30) * 255).astype(np.uint8) for q in amostra]
    return {'quadros': amostra, 'fps': fps, 'n': len(todos), 'dur': len(todos) / fps, 'dif': dif,
            'luz': np.array([float(x.mean()) for x in g]), 'mascaras': mascaras, 'tam': amostra[0].shape[1::-1], 'caminho': caminho}


def _mesmo_tamanho(a, b):
    return cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)


def _eventos(v, lim=27):
    d = v['dif']
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med)))
    l = max(lim, med + 8 * mad)
    return [i / v['fps'] for i in range(1, len(d)) if d[i] > l and d[i] >= d[i - 1] and (i + 1 >= len(d) or d[i] >= d[i + 1])]


# ------------------------------------------------------------------ os 20 críticos de vídeo
def c_tempo_trocas(s, a, ctx):
    pedido = ctx.get('trocas_alvo_s') or []
    if not pedido:
        return 1.0, 'sem marcas de tempo para conferir'
    meus = ctx.get('trocas_saida_s')
    if meus is None:
        meus = _eventos(s)
    if not meus:
        return 0.0, f'o alvo troca em {pedido} s e o seu vídeo não troca nunca'
    # F1 com tolerância de 0,35 s: troca a mais também é erro
    tol = 0.35
    acertos_p = sum(1 for p in pedido if min(abs(p - m) for m in meus) <= tol)
    acertos_m = sum(1 for m in meus if min(abs(p - m) for p in pedido) <= tol)
    prec, rev = acertos_m / len(meus), acertos_p / len(pedido)
    f1 = 0 if prec + rev == 0 else 2 * prec * rev / (prec + rev)
    return f1, ('trocas no tempo certo' if f1 > 0.9 else f'trocas fora do tempo ou a mais: {len(meus)} trocas contra {len(pedido)} do alvo (F1 {f1:.2f})')


def c_cortes(s, a, ctx):
    # mesma régua dos dois lados: os cortes que o medidor do VID&A achou (sem contar as trocas escondidas)
    if ctx.get('cortes_alvo') is not None and ctx.get('cortes_saida') is not None:
        ns, na = int(ctx['cortes_saida']), int(ctx['cortes_alvo'])
    else:
        ns, na = len(_eventos(s)), len(_eventos(a))
    if ns == na:
        return 1.0, f'{ns} cortes, igual ao alvo'
    return 1 - min(1, abs(ns - na) / max(2, na)), f'{ns} cortes contra {na} do alvo' + (' — ritmo errado' if abs(ns - na) > 1 else '')


def c_duracao(s, a, ctx):
    d = abs(s['dur'] - a['dur'])
    return max(0, 1 - d / max(1, a['dur'] * 0.3)), f'duração {s["dur"]:.1f} s contra {a["dur"]:.1f} s'


def c_movimento_total(s, a, ctx):
    ms, ma = float(np.mean(s['dif'])), float(np.mean(a['dif']))
    r = ms / max(0.1, ma)
    return min(r, 1 / max(r, 1e-6)), ('parado demais' if r < 0.6 else 'agitado demais' if r > 1.6 else 'movimento na medida') + f' ({ms:.1f} contra {ma:.1f})'


def _mov_figura(v):
    vals = []
    for m1, m2 in zip(v['mascaras'], v['mascaras'][1:]):
        u = np.logical_or(m1 > 0, m2 > 0).sum()
        vals.append(np.logical_xor(m1 > 0, m2 > 0).sum() / max(1, u))
    return float(np.mean(vals)) if vals else 0.0


def c_movimento_figura(s, a, ctx):
    fs, fa = _mov_figura(s), _mov_figura(a)
    if fa < 0.02:
        return 1.0, 'o alvo quase não mexe a figura'
    r = fs / fa
    return min(1, r) if r < 1 else min(1, 1 / r * 1.5), ('a figura não se mexe: é só a foto passando' if r < 0.3 else 'a figura mexe pouco' if r < 0.7 else 'a figura se mexe parecido') + f' ({fs:.2f} contra {fa:.2f})'


def c_silhueta(s, a, ctx):
    ious = []
    for ms, ma in zip(s['mascaras'], a['mascaras']):
        ms = _mesmo_tamanho(ma, ms) > 0
        ma = ma > 0
        u = np.logical_or(ms, ma).sum()
        if u:
            ious.append(np.logical_and(ms, ma).sum() / u)
    v = float(np.mean(ious)) if ious else 0
    return v, f'silhueta parecida com a do alvo em {v * 100:.0f}%'


def _centro_tamanho(m):
    ys, xs = np.where(m > 0)
    if len(ys) < 10:
        return None
    return xs.mean() / m.shape[1], ys.mean() / m.shape[0], len(ys) / m.size


def c_posicao(s, a, ctx):
    d = []
    for ms, ma in zip(s['mascaras'], a['mascaras']):
        cs, ca = _centro_tamanho(ms), _centro_tamanho(ma)
        if cs and ca:
            d.append(math.hypot(cs[0] - ca[0], cs[1] - ca[1]))
    if not d:
        return 0.3, 'não achei a figura para comparar a posição'
    e = float(np.mean(d))
    return max(0, 1 - e / 0.35), f'figura deslocada {e * 100:.0f}% da tela em relação ao alvo'


def c_tamanho(s, a, ctx):
    r = []
    for ms, ma in zip(s['mascaras'], a['mascaras']):
        cs, ca = _centro_tamanho(ms), _centro_tamanho(ma)
        if cs and ca:
            r.append(cs[2] / max(1e-4, ca[2]))
    if not r:
        return 0.3, 'sem figura para medir o tamanho'
    x = float(np.median(r))
    return min(x, 1 / x), ('figura pequena demais' if x < 0.7 else 'figura grande demais' if x > 1.4 else 'tamanho da figura certo') + f' ({x:.2f}x)'


def c_aparencia(s, a, ctx):
    v = float(np.mean([ssim(qa, _mesmo_tamanho(qa, qs)) for qs, qa in zip(s['quadros'], a['quadros'])]))
    return v, f'aparência quadro a quadro (SSIM da régua do CIS) {v:.2f}'


def c_cor(s, a, ctx):
    de = float(np.mean([delta_e(qa, _mesmo_tamanho(qa, qs)) for qs, qa in zip(s['quadros'][::3], a['quadros'][::3])]))
    return max(0, 1 - de / 40), f'cor diferente do alvo: ΔE2000 médio {de:.1f}' + (' (dá para ver)' if de > 10 else '')


def _hist(q):
    h = cv2.calcHist([cv2.cvtColor(q, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8], [0, 180, 0, 256])
    return cv2.normalize(h, h, 1, 0, cv2.NORM_L1)


def c_paleta(s, a, ctx):
    v = float(np.mean([1 - cv2.compareHist(_hist(qs), _hist(qa), cv2.HISTCMP_BHATTACHARYYA) for qs, qa in zip(s['quadros'], a['quadros'])]))
    return v, f'paleta parecida em {v * 100:.0f}%'


def c_brilho(s, a, ctx):
    d = abs(float(np.mean(s['luz'])) - float(np.mean(a['luz'])))
    return max(0, 1 - d / 60), f'brilho {"mais escuro" if np.mean(s["luz"]) < np.mean(a["luz"]) else "mais claro"} que o alvo em {d:.0f}'


def c_contraste(s, a, ctx):
    cs = float(np.mean([q.std() for q in s['quadros']]))
    ca = float(np.mean([q.std() for q in a['quadros']]))
    r = cs / max(1, ca)
    return min(r, 1 / max(r, 1e-6)), f'contraste {r:.2f}x o do alvo'


def _nitidez(q):
    return float(cv2.Laplacian(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())


def c_nitidez(s, a, ctx):
    r = np.mean([_nitidez(q) for q in s['quadros']]) / max(1, np.mean([_nitidez(q) for q in a['quadros']]))
    return min(1, r) if r < 1 else min(1, 1.2 / r), ('borrado' if r < 0.5 else 'serrilhado/ruidoso' if r > 2 else 'nitidez ok') + f' ({r:.2f}x)'


def c_borda_preta(s, a, ctx):
    pior = 0.0
    for q in s['quadros']:
        g = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        for faixa in (g[:3], g[-3:], g[:, :3], g[:, -3:]):
            pior = max(pior, float((faixa < 8).mean()))
    return 1 - pior, 'borda preta aparecendo (a câmera saiu da foto)' if pior > 0.3 else 'sem borda preta'


def c_transicao_brusca(s, a, ctx):
    ds, da = float(np.max(s['dif'])), float(np.max(a['dif']))
    r = ds / max(1, da)
    return 1.0 if r <= 1.3 else max(0, 1 - (r - 1.3)), f'pior salto entre quadros {ds:.0f} contra {da:.0f} do alvo' + (' — transição bruta' if r > 1.3 else '')


def c_tremor(s, a, ctx):
    js = float(np.std(np.diff(s['luz']))) if len(s['luz']) > 2 else 0
    ja = float(np.std(np.diff(a['luz']))) if len(a['luz']) > 2 else 0
    r = js / max(0.2, ja)
    return 1.0 if r <= 1.5 else max(0, 1 - (r - 1.5) / 3), f'pisca/treme {r:.1f}x o alvo'


def c_deformacao(s, a, ctx):
    ar = [m.sum() / 255 for m in s['mascaras']]
    if not ar or max(ar) == 0:
        return 0.3, 'sem figura'
    cv_ = float(np.std(ar) / (np.mean(ar) + 1e-6))
    cva = float(np.std([m.sum() / 255 for m in a['mascaras']]) / (np.mean([m.sum() / 255 for m in a['mascaras']]) + 1e-6))
    r = cv_ / max(0.05, cva)
    return 1.0 if r < 1.5 else max(0, 1 - (r - 1.5) / 3), 'a figura estica e encolhe demais' if r >= 1.5 else 'forma da figura estável'


def c_halo(s, a, ctx):
    piores = []
    for q, m in zip(s['quadros'], s['mascaras']):
        if m.sum() == 0:
            continue
        borda = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        lum = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY).astype(float)
        if borda.any():
            piores.append(float(np.abs(lum[borda] - cv2.GaussianBlur(lum, (0, 0), 3)[borda]).mean()))
    if not piores:
        return 0.5, 'sem figura para olhar o recorte'
    h = float(np.mean(piores))
    return max(0, 1 - h / 40), 'contorno da figura recortado/serrilhado (halo)' if h > 20 else 'recorte limpo'


def c_som(s, a, ctx):
    tem_s, tem_a = ctx.get('som_saida'), ctx.get('som_alvo')
    if tem_a is None:
        return 1.0, 'sem informação de som'
    return (1.0, 'som presente como no alvo') if tem_s == tem_a else (0.3, 'o alvo tem som e o seu não' if tem_a else 'tem som onde o alvo não tem')


def c_identidade(s, a, ctx):
    """o topo da figura (cabeça) tem de ficar parecido do começo ao fim, mesmo trocando a roupa."""
    tops = []
    for q, m in zip(s['quadros'], s['mascaras']):
        ys, xs = np.where(m > 0)
        if len(ys) < 20:
            continue
        y0, y1 = ys.min(), ys.min() + max(4, (ys.max() - ys.min()) // 7)
        x0, x1 = xs.min(), xs.max() + 1
        tops.append(cv2.resize(q[y0:y1, x0:x1], (24, 12)))
    if len(tops) < 3:
        return 0.4, 'não achei a cabeça da figura'
    v = float(np.mean([ssim(tops[0], t) for t in tops[1:]]))
    return v, 'rosto/cabeça muda entre as trocas (deveria ser a mesma pessoa)' if v < 0.5 else 'cabeça constante'


def relativo(fn):
    """crítico que só olha a saída vira comparação com o alvo medido do mesmo jeito (calibração 17/11: o alvo contra ele
    mesmo dava 0,65 em halo e identidade, porque a régua era absoluta)."""
    def r(s, a, ctx):
        ns, fs = fn(s, a, ctx)
        na, _ = fn(a, a, ctx)
        if na <= 1e-6:
            return (1.0 if ns <= 1e-6 else ns), fs
        return min(1.0, ns / na), fs + f' (alvo {na:.2f})'
    return r


CRITICOS_VIDEO = [Critico(n, f, p) for n, f, p in (
    ('tempo das trocas', c_tempo_trocas, 2.0), ('cortes', c_cortes, 1.0), ('duração', c_duracao, 1.0),
    ('movimento total', c_movimento_total, 1.0), ('movimento da figura', c_movimento_figura, 2.0), ('silhueta', c_silhueta, 2.0),
    ('posição da figura', c_posicao, 1.0), ('tamanho da figura', c_tamanho, 1.0), ('aparência (SSIM do CIS)', c_aparencia, 1.5),
    ('cor (CIEDE2000 do CIS)', c_cor, 1.0), ('paleta', c_paleta, 1.0), ('brilho', c_brilho, 0.5), ('contraste', c_contraste, 0.5),
    ('nitidez', c_nitidez, 0.7), ('borda preta', relativo(c_borda_preta), 1.0), ('transição brusca', c_transicao_brusca, 1.0),
    ('tremor', c_tremor, 0.7), ('deformação', c_deformacao, 1.0), ('halo do recorte', relativo(c_halo), 0.7), ('identidade', relativo(c_identidade), 1.5),
    ('som', c_som, 0.5))]


def banca_video(com_audio=True):
    """18/11 (pedido do doug): com_audio liga os 5 críticos de áudio (ouvido do ORFEU) — conferem se o vídeo refeito tem
    som e se ele é igual ao do vídeo do site. Quem já usa banca_video() sem argumento ganha os críticos de áudio; os outros
    programas que só querem imagem chamam banca_video(com_audio=False)."""
    lista = list(CRITICOS_VIDEO)
    if com_audio:
        try:
            from . import criticos_audio as CA
        except ImportError:
            import criticos_audio as CA
        lista += [Critico(n, f, p) for n, f, p in CA.CRITICOS]
    return Banca(lista)
