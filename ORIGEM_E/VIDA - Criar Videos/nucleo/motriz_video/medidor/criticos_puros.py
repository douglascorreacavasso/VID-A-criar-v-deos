import numpy as np
def _eventos(v, lim=27):
    d = v['dif']
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med)))
    l = max(lim, med + 8 * mad)
    return [i / v['fps'] for i in range(1, len(d)) if d[i] > l and d[i] >= d[i - 1] and (i + 1 >= len(d) or d[i] >= d[i + 1])]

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