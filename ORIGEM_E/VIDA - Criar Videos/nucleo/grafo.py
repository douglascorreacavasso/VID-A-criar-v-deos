# -*- coding: utf-8 -*-
"""Aprendizado do VID&A no formato do cérebro (contrato GEP V1) — Claude, 16/11/2026, infraestrutura.

Arquivo: E:\\NERAEL_GEP\\vida.gep.sqlite (VIDA_GEP muda o lugar, para testes). Um fio só fala com o sqlite.
- nós: peças (camera:*, transicao:*, papel:*, estilo:*, modo:*, defeito:*), receitas, arquivos (vídeo do corpus = modelo_externo_alvo,
  só como alvo; nunca vira conhecimento), variáveis (duração de cena, limite de corte);
- arestas: receita usa peça; peça antes_de peça (a ordem que funciona); defeito causa/corrige;
- episódios: cada vídeo criado, com as peças usadas; a nota do doug (avaliação às cegas) reforça ou enfraquece.
"""
import json
import os
import queue
import threading

try:
    from . import pecas
except ImportError:
    import pecas

CAMINHO = os.environ.get('VIDA_GEP', r'E:\NERAEL_GEP\vida.gep.sqlite')
VERSAO = 'VIDA_V1_16NOV2026'


class Grafo(threading.Thread):
    def __init__(self, caminho=None):
        super().__init__(daemon=True)
        self.caminho = caminho or CAMINHO
        self.fila = queue.Queue()
        self.ok, self.erro = False, ''
        self.pronto = threading.Event()
        self.start()
        self.pronto.wait(20)

    def run(self):
        try:
            if pecas.GEP is None:
                raise RuntimeError('gep.py não carregou: ' + json.dumps(pecas.ORIGEM.get('gep', {}), ensure_ascii=False))
            self.g = pecas.GEP('vida', self.caminho, versao_programa=VERSAO, autor='vida')
            self.ok = True
        except Exception as ex:
            self.erro = repr(ex)[:300]
        self.pronto.set()
        while True:
            fn, args, resp = self.fila.get()
            if fn is None:
                break
            try:
                resp.put((True, fn(*args)))
            except Exception as ex:
                resp.put((False, repr(ex)[:400]))
        try:
            self.g.fechar()
        except Exception:
            pass

    def _chamar(self, fn, *args, espera=60):
        if not self.ok:
            raise RuntimeError('grafo indisponível: ' + self.erro)
        r = queue.Queue()
        self.fila.put((fn, args, r))
        ok, v = r.get(timeout=espera)
        if not ok:
            raise RuntimeError(v)
        return v

    def fechar(self):
        self.fila.put((None, None, None))

    # ------------------------------------------------------------ peças
    def _peca(self, g, tipo, nome, origem='claude_infraestrutura'):
        textos = {'camera': 'câmera', 'transicao': 'transição', 'papel': 'papel da referência', 'estilo': 'estilo', 'modo': 'modo de criação',
                  'defeito': 'defeito', 'som': 'som'}
        return g.no(f'{tipo}_{nome}', f'{textos.get(tipo, tipo)}: {nome}', tipo='procedimento' if tipo in ('camera', 'transicao') else
                    'padrao' if tipo == 'defeito' else 'conceito', camada=tipo, origem=origem)

    def aprender_corpus(self, item):
        """item: {'feed_id', 'video', 'comp', 'medidas', 'alinhar', 'receita', 'ficha'}"""
        def fn(item):
            g = self.g
            with g.lote():
                arq = g.no_arquivo(item['video'], f"alvo PixVerse {item['feed_id']} ({item['ficha'].get('modelo', '?')})", origem='modelo_externo_alvo')
                sha = json.loads(g.con.execute('SELECT fatos FROM gep_nos WHERE id=?', (arq,)).fetchone()[0])['sha256']
                ja_tinha = g.con.execute('SELECT 1 FROM gep_nos WHERE id=?', (f"vida:receita_pv_{item['feed_id']}",)).fetchone() is not None
                rec = g.no(f"receita_pv_{item['feed_id']}", f"receita medida do vídeo {item['feed_id']}: {item['ficha'].get('titulo', '')}"[:200],
                           tipo='receita', camada='corpus', fatos={'derivado_de': sha, 'pecas': len(item['receita']),
                                                                   'nota_tempo': item['alinhar'].get('nota_tempo')}, origem='uso_programa')
                g.aresta(rec, arq, 'exemplo_de', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
                modo = self._peca(g, 'modo', (item['ficha'].get('modo') or 'desconhecido').split(' ')[0])
                g.aresta(rec, modo, 'parte_de', 1.0, origem='uso_programa')
                for e in item['comp'].get('estilo', {}):
                    g.aresta(rec, self._peca(g, 'estilo', e), 'usa', 1.0, origem='uso_programa')
                for nome, r in item['comp'].get('referencias', {}).items():
                    g.aresta(rec, self._peca(g, 'papel', r['papel']), 'usa', 1.0, origem='uso_programa')
                ant = None
                for p in item['receita']:
                    c = self._peca(g, 'camera', p['camera'])
                    t = self._peca(g, 'transicao', p['transicao'])
                    g.aresta(rec, c, 'usa', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
                    g.aresta(rec, t, 'usa', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
                    if ant and ant != c:              # a mesma câmera repetida não vira laço (o validador avisa nó ligado a ele mesmo)
                        a = g.aresta(ant, c, 'antes_de', 1.0, fatos={'derivado_de': sha}, origem='uso_programa')
                        if not ja_tinha:          # medir de novo o mesmo vídeo não conta como uso novo
                            g.con.execute('UPDATE gep_arestas SET usos=usos+1 WHERE id=?', (a,))
                    ant = c
                g.variavel('cena_media_s', item['medidas']['ritmo'].get('cena_media_s', 0), 0, 60, 's', origem='uso_programa')
            return rec
        return self._chamar(fn, item)

    def registrar_criacao(self, entrada, saida, plano, origem='uso_programa'):
        def fn():
            g = self.g
            with g.lote():
                nos = []
                for c in plano.get('cenas', []):
                    nos.append(self._peca(g, 'camera', c.get('camera', 'fixa')))
                    nos.append(self._peca(g, 'transicao', c.get('transicao', 'corte')))
                for s in (plano.get('som') or {}).get('sfx', []):
                    nos.append(self._peca(g, 'som', s))
                nos = list(dict.fromkeys(nos))
                arq = g.no_arquivo(saida, 'vídeo criado pelo VID&A', origem=origem) if saida and os.path.exists(saida) else None
                if arq:
                    nos.append(arq)
                return g.episodio(entrada=str(entrada)[:600], saida_arquivo=saida if arq else None, nos=nos, origem=origem)
        return self._chamar(fn)

    def avaliar(self, episodio, nota, texto='', defeitos=(), origem='douglas_feedback'):
        def fn():
            g = self.g
            g.feedback(episodio, max(0.0, min(1.0, float(nota))), texto, origem=origem)
            r = g.con.execute('SELECT nos FROM gep_episodios WHERE id=?', (episodio,)).fetchone()
            nos = json.loads(r[0]) if r else []
            for d in defeitos:
                dn = self._peca(g, 'defeito', str(d)[:40], origem=origem)
                for n in nos:
                    if ':camera_' in n or ':transicao_' in n:
                        a = g.aresta(n, dn, 'causa', 0.5, origem=origem)
                        g.con.execute('UPDATE gep_arestas SET usos=usos+1, falhas=falhas+1 WHERE id=?', (a,))
            g.con.commit()
            return True
        return self._chamar(fn)

    def pesos(self):
        """nota de cada peça: frequência no corpus + sucessos − falhas nas avaliações. Usado pelo planejador."""
        def fn():
            out = {}
            for nid, texto in self.g.con.execute("SELECT id, texto FROM gep_nos WHERE camada IN ('camera','transicao','som')"):
                u, s, f = self.g.con.execute('SELECT COALESCE(SUM(usos),0), COALESCE(SUM(sucessos),0), COALESCE(SUM(falhas),0) FROM gep_arestas WHERE para=? OR de=?', (nid, nid)).fetchone()
                out[nid.split(':', 1)[1]] = {'usos': u, 'sucessos': s, 'falhas': f, 'nota': round((1 + s) / (2 + s + f), 3), 'texto': texto}
            return out
        return self._chamar(fn)

    def sequencias(self):
        """pares câmera -> câmera vistos (antes_de), com uso: a ordem que já funcionou."""
        def fn():
            return [(de.split(':', 1)[1], para.split(':', 1)[1], usos, sucessos, falhas) for de, para, usos, sucessos, falhas in
                    self.g.con.execute("SELECT de, para, usos, sucessos, falhas FROM gep_arestas WHERE tipo='antes_de'")]
        return self._chamar(fn)

    def resumo(self):
        def fn():
            c = self.g.con
            n = c.execute('SELECT COUNT(*) FROM gep_nos').fetchone()[0]
            a = c.execute('SELECT COUNT(*) FROM gep_arestas').fetchone()[0]
            e = c.execute('SELECT COUNT(*) FROM gep_episodios').fetchone()[0]
            av = c.execute('SELECT COUNT(*) FROM gep_episodios WHERE nota IS NOT NULL').fetchone()[0]
            cam = c.execute("SELECT camada, COUNT(*) FROM gep_nos GROUP BY camada").fetchall()
            top = c.execute("SELECT de, para, tipo, usos, sucessos, falhas, peso FROM gep_arestas ORDER BY usos DESC, sucessos DESC LIMIT 40").fetchall()
            ult = c.execute("SELECT id, quando, entrada, nota, feedback FROM gep_episodios ORDER BY quando DESC LIMIT 15").fetchall()
            return {'arquivo': self.caminho, 'nos': n, 'arestas': a, 'episodios': e, 'avaliados': av, 'camadas': dict(cam),
                    'arestas_mais_usadas': [dict(zip(('de', 'para', 'tipo', 'usos', 'sucessos', 'falhas', 'peso'), x)) for x in top],
                    'ultimos_episodios': [dict(zip(('id', 'quando', 'entrada', 'nota', 'feedback'), x)) for x in ult]}
        return self._chamar(fn)
