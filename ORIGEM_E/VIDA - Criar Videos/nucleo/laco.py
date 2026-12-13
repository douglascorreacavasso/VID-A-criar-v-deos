# -*- coding: utf-8 -*-
"""Laço de crítica e refação (Claude, 17/11/2026, infraestrutura) — GENÉRICO, para qualquer programa do doug.

    laco = Laco(gerar, julgar, espaco, pasta_estado)
    laco.rodar(ciclos=300, horas=None, parar_se=PARAR.txt)

- gerar(params, caminho_saida) -> caminho do artefato (vídeo, imagem, site...);
- julgar(caminho) -> {'nota': 0..1, 'criticas': [{'critico','nota','critica'}...]} (a Banca de criticos.py);
- espaco: {'nome': ('real', min, max) | ('inteiro', min, max) | ('escolha', [opções]) | ('bool',)}.
A cada ciclo muda 1 a 3 parâmetros (passo maior quando está travado), gera, a banca julga, e SÓ FICA O QUE SOBE.
Grava: estado.json (melhor até agora, retoma depois de queda), historico.jsonl (cada ciclo, com a pior crítica),
melhor.<ext> (o melhor artefato). Para ao chegar em `meta` (ninguém reclamando abaixo de `meta_pior`), no tempo ou no PARAR.txt.

25/11 (uso do aprendido, opcional, quem não passa continua igual):
- sementes=[params, ...]: depois da base, as próximas tentativas são essas (receitas aprendidas), antes de sortear;
- guia=fn(pior_critico) -> {param: (peso, direção)}: escolhe QUAL parâmetro mexer conforme o pior crítico da melhor
  réplica (regras de conserto) e para que lado; `livre` (0,3) das mutações continua sorteando à toa.
"""
import json
import math
import os
import random
import shutil
import time


def _gravar(caminho, obj):
    tmp = caminho + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, caminho)


class Laco:
    def __init__(self, gerar, julgar, espaco, pasta, base=None, semente=None, ext='.mp4', aoregistrar=None, meta=0.9, meta_pior=0.75,
                 sementes=None, guia=None, livre=0.3, piso=0.12):
        self.gerar, self.julgar, self.espaco, self.pasta, self.ext = gerar, julgar, espaco, pasta, ext
        self.sementes, self.guia, self.livre, self.piso = list(sementes or []), guia, livre, piso
        self.aoregistrar = aoregistrar
        self.meta, self.meta_pior = meta, meta_pior
        os.makedirs(pasta, exist_ok=True)
        self.arq_estado = os.path.join(pasta, 'estado.json')
        self.arq_hist = os.path.join(pasta, 'historico.jsonl')
        self.rnd = random.Random(semente if semente is not None else int(time.time()))
        est = None
        if os.path.exists(self.arq_estado):
            try:
                est = json.load(open(self.arq_estado, encoding='utf-8'))
            except Exception:
                est = None
        self.estado = est or {'ciclos': 0, 'melhor': None, 'melhor_params': dict(base or self.aleatorio()), 'aceitos': 0, 'parado_desde': 0,
                              'inicio': time.strftime('%Y-%m-%d %H:%M:%S')}

    # -------------------------------------------------- parâmetros
    def aleatorio(self):
        return {k: self._sortear(v) for k, v in self.espaco.items()}

    def _sortear(self, v):
        t = v[0]
        if t == 'real':
            return self.rnd.uniform(v[1], v[2])
        if t == 'inteiro':
            return self.rnd.randint(v[1], v[2])
        if t == 'escolha':
            return self.rnd.choice(v[1])
        return self.rnd.random() < 0.5

    def _escolher_chaves(self, n):
        """sem guia: sorteio igual. Com guia: peso de cada parâmetro pelo conserto do pior crítico atual."""
        chaves = list(self.espaco)
        m = self.estado.get('melhor') or {}
        pior = ((m.get('criticas') or [{}])[0] or {}).get('critico')
        regras = self.guia(pior) if (self.guia and pior) else {}
        self._guiada = False
        if not regras or self.rnd.random() < self.livre:
            return self.rnd.sample(chaves, min(n, len(chaves))), {}
        self._guiada = True
        pesos = {k: max(self.piso, regras.get(k, (0, 0))[0]) for k in chaves}
        escolhidas = []
        for _ in range(min(n, len(chaves))):
            tot = sum(pesos[k] for k in chaves if k not in escolhidas)
            r, acc = self.rnd.random() * tot, 0.0
            for k in chaves:
                if k in escolhidas:
                    continue
                acc += pesos[k]
                if acc >= r:
                    escolhidas.append(k)
                    break
        return escolhidas, {k: regras[k][1] for k in escolhidas if k in regras}

    def mutar(self, p):
        q = dict(p)
        travado = self.estado['parado_desde']
        n = 1 + (self.rnd.random() < 0.5) + (travado > 20)
        escala = 0.15 * (1 + min(4, travado / 15))
        chaves, direcao = self._escolher_chaves(n)
        self.ultima_guia = {'chaves': chaves, 'direcao': direcao}
        for k in chaves:
            v = self.espaco[k]
            passo = self.rnd.gauss(0, 1)
            if direcao.get(k) and self.rnd.random() < 0.7:       # para o lado que já consertou esse crítico
                passo = abs(passo) * direcao[k]
            if v[0] == 'real':
                q[k] = min(v[2], max(v[1], q.get(k, (v[1] + v[2]) / 2) + passo * (v[2] - v[1]) * escala))
            elif v[0] == 'inteiro':
                q[k] = int(min(v[2], max(v[1], round(q.get(k, v[1]) + passo * max(1, (v[2] - v[1]) * escala)))))
            else:
                q[k] = self._sortear(v)
        if travado > 60 and self.rnd.random() < 0.2:        # muito tempo sem subir: pula para outro lugar do espaço
            q = self.aleatorio()
        return q

    # -------------------------------------------------- ciclo
    def ciclo(self):
        e = self.estado
        self.ultima_guia, self._guiada = None, False
        feitas = e.get('sementes_feitas', 0)
        if e['melhor'] is None:
            params, origem = e['melhor_params'], 'base'
        elif feitas < len(self.sementes):
            params, origem = dict(self.sementes[feitas]), f'semente {feitas + 1} (aprendido)'
            e['sementes_feitas'] = feitas + 1
        else:
            params = self.mutar(e['melhor_params'])
            origem = 'mutação guiada' if self._guiada else 'mutação'
        saida = os.path.join(self.pasta, f'tentativa{self.ext}')
        t0 = time.time()
        try:
            art = self.gerar(params, saida)
            j = self.julgar(art)
        except Exception as ex:
            j = {'nota': 0.0, 'criticas': [{'critico': 'gerar', 'nota': 0, 'critica': f'{type(ex).__name__}: {ex}'[:200]}]}
            art = None
        e['ciclos'] += 1
        subiu = art is not None and (e['melhor'] is None or j['nota'] > e['melhor']['nota'] + 1e-4)
        pior = j['criticas'][0] if j.get('criticas') else {}
        linha = {'ciclo': e['ciclos'], 'quando': time.strftime('%H:%M:%S'), 'nota': j['nota'], 'subiu': subiu,
                 'pior': {'critico': pior.get('critico'), 'nota': pior.get('nota'), 'critica': pior.get('critica')},
                 'segundos': round(time.time() - t0, 1), 'params': params, 'origem': origem}
        with open(self.arq_hist, 'a', encoding='utf-8') as f:
            f.write(json.dumps(linha, ensure_ascii=False) + '\n')
        if subiu:
            antes = e['melhor']['nota'] if e['melhor'] else None
            e['melhor'] = {'nota': j['nota'], 'criticas': j['criticas'], 'ciclo': e['ciclos'], 'antes': antes}
            e['melhor_params'] = params
            e['aceitos'] += 1
            e['parado_desde'] = 0
            shutil.copyfile(art, os.path.join(self.pasta, f'melhor{self.ext}'))
        else:
            e['parado_desde'] += 1
        if self.aoregistrar:
            try:
                self.aoregistrar(params, j, subiu)
            except Exception:
                pass
        e['atualizado'] = time.strftime('%Y-%m-%d %H:%M:%S')
        _gravar(self.arq_estado, e)
        return linha

    def satisfeito(self):
        m = self.estado['melhor']
        validas = [c['nota'] for c in (m or {}).get('criticas', []) if c.get('peso', 1) > 0]
        return bool(m) and m['nota'] >= self.meta and bool(validas) and min(validas) >= self.meta_pior

    def rodar(self, ciclos=None, horas=None, parar_se=None, log=print):
        fim = time.time() + horas * 3600 if horas else None
        feitos = 0
        while True:
            if parar_se and os.path.exists(parar_se):
                log('PARAR.txt encontrado: parei com calma')
                break
            if ciclos is not None and feitos >= ciclos:
                break
            if fim and time.time() > fim:
                break
            if self.satisfeito():
                log('a banca parou de reclamar: meta atingida')
                break
            l = self.ciclo()
            feitos += 1
            log(f"ciclo {l['ciclo']}: nota {l['nota']:.3f}{' SUBIU' if l['subiu'] else ''} · pior: {l['pior'].get('critico')} ({l['pior'].get('nota')})")
        return self.estado
