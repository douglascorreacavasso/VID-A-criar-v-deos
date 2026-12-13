# -*- coding: utf-8 -*-
"""Criatividade do VID&A com os programas da Mesa Criativa do Nerael, SEPARADOS do cérebro (Claude, 16/11/2026, infraestrutura).

- P22 Construtor por restrições (Wave Function Collapse): aprende das receitas medidas quais peças (câmera + transição) podem vir
  uma depois da outra e monta sequências NOVAS que respeitam tudo o que foi visto. Peça nunca vista não aparece.
- P23 Mistura conceitual: junta dois vídeos do corpus (quadro {papel: valor}) e aponta a TENSÃO entre eles: é dali que sai a ideia nova.
- P16 Novidade e espécies: dá nota de novidade a cada variação, para não sair seis vezes a mesma coisa.
Tudo o que sai daqui é "hipótese": vira vídeo de prévia e só vira peso no grafo depois da nota do doug.
"""
import random

try:
    from . import pecas
except ImportError:
    import pecas


class Criativo:
    def __init__(self, semente=16):
        p4 = pecas.criativa
        self.ok = p4 is not None
        self.rnd = random.Random(semente)
        self.wfc = p4.ConstrutorRestricoes() if self.ok else None
        self.mistura = p4.MisturaConceitual() if self.ok else None
        self.novidade = p4.NovidadeEspecies(k=4) if self.ok else None
        self.quadros = {}
        self.n_receitas = 0

    def aprender_receita(self, nome, pecas_receita, comp=None, ficha=None):
        if not self.ok or not pecas_receita:
            return 0
        seq = [f"{p['camera']}|{p['transicao']}" for p in pecas_receita]
        n = self.wfc.aprender(seq)
        self.n_receitas += 1
        comp = comp or {}
        f = comp.get('formato', {})
        q = {'proporcao': f.get('proporcao', '?'), 'duracao': str(f.get('duracao_s', '?')),
             'camera': max(comp.get('camera', {'fixa': 1}).items(), key=lambda kv: kv[1])[0] if comp.get('camera') else 'fixa',
             'transicao': max(comp.get('transicao', {'corte': 1}).items(), key=lambda kv: kv[1])[0] if comp.get('transicao') else 'corte',
             'som': ','.join(sorted(comp.get('som', {}))) or 'nenhum',
             'estilo': max(comp.get('estilo', {'livre': 1}).items(), key=lambda kv: kv[1])[0] if comp.get('estilo') else 'livre',
             'modo': (ficha or {}).get('modo', '?'), 'ritmo': f"{len(pecas_receita)} peças"}
        self.quadros[nome] = q
        return n

    def sequencias(self, n_cenas, quantas=6, fixos=None):
        """quantas sequências novas de n_cenas peças. fixos: {indice: 'camera|transicao'}."""
        if not self.ok or not self.wfc.freq:
            return []
        out, vistos = [], set()
        fx = {(i,): v for i, v in (fixos or {}).items() if v in self.wfc.freq}
        for _ in range(quantas * 5):
            r = self.wfc.construir([max(1, min(int(n_cenas), 60))], self.rnd, fixos=fx, tentativas=20)
            if r.get('status') != 'ok':
                continue
            seq = [r['grade'][(i,)] for i in range(n_cenas)]
            k = tuple(seq)
            if k in vistos:
                continue
            vistos.add(k)
            nota = self.novidade.avaliar(seq) or {'novidade': 0}
            out.append({'pecas': [{'camera': s.split('|')[0], 'transicao': s.split('|')[1]} for s in seq],
                        'novidade': round(nota.get('novidade', 0), 3), 'tipo': 'hipotese'})
            if len(out) >= quantas:
                break
        return sorted(out, key=lambda x: -x['novidade'])

    def misturar(self, nome_a, nome_b):
        if not self.ok or nome_a not in self.quadros or nome_b not in self.quadros:
            return {'status': 'sem_material'}
        self.mistura.vistos.discard(tuple(sorted((str(nome_a), str(nome_b)))))   # pode pedir a mesma mistura de novo
        return self.mistura.misturar(nome_a, self.quadros[nome_a], nome_b, self.quadros[nome_b], self.rnd)

    def estado(self):
        return {'ligada': self.ok, 'receitas_aprendidas': self.n_receitas,
                'pecas_conhecidas': len(self.wfc.freq) if self.ok else 0,
                'vizinhancas': sum(len(v) for v in self.wfc.viz.get(0, {}).values()) if self.ok else 0,
                'origem': pecas.ORIGEM.get('programas4', {})}
