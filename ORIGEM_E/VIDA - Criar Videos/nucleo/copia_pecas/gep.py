# -*- coding: utf-8 -*-
"""GEP V1 — Grafo de Experiência do Programa (biblioteca única para todos os programas do Douglas).

Contrato: CONTRATO_GEP_V1.md (mesma pasta). Cada programa (Orfeu, HIPNO·LAB, jogo, vídeos, Ocrota, CIS, Baixador...) guarda o
que aprende NO FORMATO DO CÉREBRO DO NERAEL (nós, arestas com peso, frequência de uso, variáveis, episódios, proveniência),
num arquivo próprio <programa>.gep.sqlite. Depois, um importador único encaixa esse pedaço no cérebro como região.
Os programas NUNCA escrevem no cérebro (.ngb) direto.

Uso mínimo dentro de um programa:
    from gep import GEP
    g = GEP('orfeu', r'E:\\NERAEL_GEP\\orfeu.gep.sqlite', versao_programa='V8')
    n1 = g.no('timbre_quente', 'timbre quente', tipo='conceito', camada='audio')
    n2 = g.variavel('reverb_decay', 1.8, minimo=0.1, maximo=8.0, unidade='s', de=n1)
    ep = g.episodio(entrada='voz feminina calma', saida_arquivo=r'E:\\...\\saida_001.wav', nos=[n1, n2])
    g.feedback(ep, nota=0.8, texto='ficou bom, só o fim cortou', origem='douglas_feedback')   # reforça as arestas do episódio
    g.fechar()
"""
import hashlib
import json
import math
import os
import re
import sqlite3
import time

VERSAO_CONTRATO = 'GEP_V1_2026-11-15'
ORIGENS = {'douglas_feedback', 'uso_programa', 'simulacao_propria', 'claude_infraestrutura', 'modelo_externo_alvo'}
TIPOS_NO = {'conceito', 'acao', 'procedimento', 'variavel', 'padrao', 'entidade', 'regra', 'receita', 'estado', 'arquivo', 'palavra'}
TIPOS_ARESTA = {'causa', 'parte_de', 'usa', 'variavel_de', 'antes_de', 'similar_a', 'oposto_de', 'gera', 'corrige',
                'exemplo_de', 'receita_de', 'coativacao', 'nome_de', 'eh'}
ID_RE = re.compile(r'^[a-z0-9_]{1,40}:[a-z0-9_.\-]{1,120}$')
TEXTO_MAX = 600          # texto longo vai como arquivo (caminho + sha256), não dentro do grafo


def _agora():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def _slug(s):
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9_.\-]+', '_', s).strip('_')[:120] or 'x'


SCHEMA = '''
CREATE TABLE IF NOT EXISTS gep_meta(chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS gep_nos(id TEXT PRIMARY KEY, texto TEXT NOT NULL, tipo TEXT NOT NULL, camada TEXT NOT NULL,
    massa REAL NOT NULL DEFAULT 1.0, fatos TEXT NOT NULL DEFAULT '{}', origem TEXT NOT NULL, autor TEXT NOT NULL,
    criado TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'ativo');
CREATE TABLE IF NOT EXISTS gep_arestas(id TEXT PRIMARY KEY, de TEXT NOT NULL, para TEXT NOT NULL, tipo TEXT NOT NULL,
    peso REAL NOT NULL, fatos TEXT NOT NULL DEFAULT '{}', origem TEXT NOT NULL, autor TEXT NOT NULL, criado TEXT NOT NULL,
    usos INTEGER NOT NULL DEFAULT 0, sucessos INTEGER NOT NULL DEFAULT 0, falhas INTEGER NOT NULL DEFAULT 0,
    energia REAL NOT NULL DEFAULT 0, ultimo_uso TEXT, estado TEXT NOT NULL DEFAULT 'ativa',
    UNIQUE(de, para, tipo));
CREATE TABLE IF NOT EXISTS gep_variaveis(no_id TEXT PRIMARY KEY, nome TEXT NOT NULL, valor REAL, minimo REAL, maximo REAL,
    unidade TEXT, historico TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS gep_episodios(id TEXT PRIMARY KEY, quando TEXT NOT NULL, entrada TEXT, entrada_sha TEXT,
    saida_arquivo TEXT, saida_sha TEXT, nos TEXT NOT NULL DEFAULT '[]', nota REAL, feedback TEXT, origem TEXT NOT NULL,
    autor TEXT NOT NULL);
'''


class GEP:
    def __init__(self, programa, caminho, versao_programa='', autor='programa'):
        self.programa = _slug(programa)
        self.autor = autor
        pasta = os.path.dirname(os.path.abspath(caminho))
        # 22/11 (Claude): não cria mais a pasta do grafo sozinho (em 21/11 a pasta movida virou casca vazia e o
        # aprendizado se dividiu). Pasta nova de verdade: GEP_PODE_CRIAR_PASTA=1.
        if not os.path.isdir(pasta):
            # só a pasta COMUM dos grafos (NERAEL_GEP) é protegida; pasta própria de programa ou de teste ainda é criada
            if 'NERAEL_GEP' in pasta.upper() and os.environ.get('GEP_PODE_CRIAR_PASTA') != '1':
                raise FileNotFoundError(f'pasta do grafo não existe: {pasta} (disco desligado ou pasta movida?). '
                                        'Nada foi criado, para não dividir o aprendizado. Pasta nova de propósito: GEP_PODE_CRIAR_PASTA=1')
            os.makedirs(pasta, exist_ok=True)
        self.con = sqlite3.connect(caminho)
        self._em_lote = 0
        try:
            self.con.execute('PRAGMA journal_mode=WAL')     # gravação mais rápida no E: sem perder segurança
        except Exception:
            pass
        self.con.executescript(SCHEMA)
        for k, v in (('contrato', VERSAO_CONTRATO), ('programa', self.programa), ('versao_programa', versao_programa)):
            self.con.execute('INSERT OR REPLACE INTO gep_meta VALUES(?,?)', (k, v))
        self.con.execute('INSERT OR IGNORE INTO gep_meta VALUES(?,?)', ('criado', _agora()))
        self._commit()

    # ------------------------------------------------------------------ nós
    def _id(self, nome):
        return f'{self.programa}:{_slug(nome)}'

    def no(self, nome, texto, tipo='conceito', camada='geral', massa=1.0, fatos=None, origem='uso_programa'):
        assert tipo in TIPOS_NO, f'tipo de nó desconhecido: {tipo}'
        assert origem in ORIGENS, f'origem inválida: {origem}'
        texto = str(texto)
        assert len(texto) <= TEXTO_MAX, 'texto longo: guarde como arquivo (no_arquivo) e ligue'
        nid = self._id(nome)
        if not self.con.execute('SELECT 1 FROM gep_nos WHERE id=?', (nid,)).fetchone():   # nunca duplica: reaproveita
            self.con.execute('INSERT INTO gep_nos(id,texto,tipo,camada,massa,fatos,origem,autor,criado) VALUES(?,?,?,?,?,?,?,?,?)',
                             (nid, texto, tipo, _slug(camada), float(massa), json.dumps(fatos or {}, ensure_ascii=False),
                              origem, self.autor, _agora()))
            self._commit()
        return nid

    def no_arquivo(self, caminho, descricao='', origem='uso_programa'):
        sha = _sha_arquivo(caminho)
        return self.no('arq_' + sha[:16], descricao or os.path.basename(caminho), tipo='arquivo', camada='arquivos',
                       fatos={'caminho': str(caminho), 'sha256': sha}, origem=origem)

    def variavel(self, nome, valor, minimo=None, maximo=None, unidade='', de=None, origem='uso_programa'):
        nid = self.no('var_' + nome, nome, tipo='variavel', camada='variaveis', origem=origem)
        r = self.con.execute('SELECT historico FROM gep_variaveis WHERE no_id=?', (nid,)).fetchone()
        hist = json.loads(r[0]) if r else []
        hist = (hist + [[_agora(), valor]])[-200:]
        self.con.execute('INSERT OR REPLACE INTO gep_variaveis(no_id,nome,valor,minimo,maximo,unidade,historico) VALUES(?,?,?,?,?,?,?)',
                         (nid, nome, valor, minimo, maximo, unidade, json.dumps(hist)))
        self._commit()
        if de:
            self.aresta(nid, de, 'variavel_de', 1.0, origem=origem)
        return nid

    # ------------------------------------------------------------------ arestas
    def aresta(self, de, para, tipo='coativacao', peso=1.0, fatos=None, origem='uso_programa'):
        assert tipo in TIPOS_ARESTA, f'tipo de aresta desconhecido: {tipo}'
        assert origem in ORIGENS, f'origem inválida: {origem}'
        assert math.isfinite(float(peso)), 'peso precisa ser número finito'
        r = self.con.execute('SELECT id FROM gep_arestas WHERE de=? AND para=? AND tipo=?', (de, para, tipo)).fetchone()
        if r:
            return r[0]                                   # mesma ligação: não duplica (reforço é por uso/feedback)
        eid = f'{self.programa}:e_' + hashlib.sha1(f'{de}|{para}|{tipo}'.encode()).hexdigest()[:20]
        self.con.execute('INSERT INTO gep_arestas(id,de,para,tipo,peso,fatos,origem,autor,criado) VALUES(?,?,?,?,?,?,?,?,?)',
                         (eid, de, para, tipo, float(peso), json.dumps(fatos or {}, ensure_ascii=False), origem, self.autor, _agora()))
        self._commit()
        return eid

    # ------------------------------------------------------------------ experiência
    def episodio(self, entrada='', saida_arquivo=None, nos=(), origem='uso_programa'):
        assert origem in ORIGENS
        ent = str(entrada)[:TEXTO_MAX]
        eid = f'{self.programa}:ep_' + hashlib.sha1(f'{_agora()}|{ent}|{time.time()}'.encode()).hexdigest()[:16]
        self.con.execute('INSERT INTO gep_episodios(id,quando,entrada,entrada_sha,saida_arquivo,saida_sha,nos,origem,autor) VALUES(?,?,?,?,?,?,?,?,?)',
                         (eid, _agora(), ent, hashlib.sha256(str(entrada).encode()).hexdigest(), saida_arquivo,
                          _sha_arquivo(saida_arquivo) if saida_arquivo and os.path.exists(saida_arquivo) else None,
                          json.dumps(list(nos)), origem, self.autor))
        lista = list(nos)                                  # nós usados juntos ganham coativação (frequência de uso)
        for i in range(len(lista)):
            for j in range(i + 1, len(lista)):
                a = self.aresta(lista[i], lista[j], 'coativacao', 0.1, origem=origem)
                self.con.execute('UPDATE gep_arestas SET usos=usos+1, ultimo_uso=? WHERE id=?', (_agora(), a))
        self._commit()
        return eid

    def feedback(self, episodio_id, nota, texto='', origem='douglas_feedback'):
        """nota de 0 a 1. Acima de 0,5 reforça as ligações do episódio (sucesso); abaixo enfraquece (falha). Nada é apagado."""
        assert origem in ORIGENS and 0.0 <= float(nota) <= 1.0
        self.con.execute('UPDATE gep_episodios SET nota=?, feedback=? WHERE id=?', (float(nota), str(texto)[:TEXTO_MAX], episodio_id))
        nos = json.loads(self.con.execute('SELECT nos FROM gep_episodios WHERE id=?', (episodio_id,)).fetchone()[0])
        delta = float(nota) - 0.5
        q = ','.join('?' * len(nos))
        if nos:
            col = 'sucessos' if delta >= 0 else 'falhas'
            self.con.execute(f'UPDATE gep_arestas SET {col}={col}+1, energia=energia+?, peso=MAX(0.0, peso+?) '
                             f'WHERE de IN ({q}) AND para IN ({q})', (abs(delta), delta * 0.2) + tuple(nos) + tuple(nos))
        self._commit()

    def _commit(self):
        if not getattr(self, '_em_lote', 0):
            self.con.commit()

    def lote(self):
        """Gravação em lote (uma transação só). Uso: `with g.lote(): ... milhares de g.no/g.aresta ...`.
        Dentro do lote não há commit por chamada; no fim, um commit. Se der erro no meio, nada do lote fica pela metade.
        Fora do `with`, o comportamento é o de sempre (commit a cada chamada)."""
        gep = self

        class _Lote:
            def __enter__(self_):
                gep._em_lote = getattr(gep, '_em_lote', 0) + 1
                if gep._em_lote == 1:
                    gep.con.commit()
                    gep.con.execute('PRAGMA synchronous=NORMAL')
                    gep.con.execute('BEGIN')
                return gep

            def __exit__(self_, tipo, valor, tb):
                gep._em_lote -= 1
                if gep._em_lote == 0:
                    if tipo is None:
                        gep.con.commit()
                    else:
                        gep.con.rollback()
                    gep.con.execute('PRAGMA synchronous=FULL')
                return False
        return _Lote()

    def fechar(self):
        self._em_lote = 0
        self.con.commit()
        self.con.close()


def _sha_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()
