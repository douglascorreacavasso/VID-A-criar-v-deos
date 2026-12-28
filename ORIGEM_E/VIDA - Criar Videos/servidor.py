# -*- coding: utf-8 -*-
"""Servidor local do VID&A (Claude, 16/11/2026, infraestrutura). Só escuta em 127.0.0.1.

Liga as 13 telas (pasta web) ao núcleo: leitor de pedido, medidor, motor, receitas, criatividade separada e grafo GEP.
Fila de trabalhos: UM trabalho por vez (prévias e finais); o vídeo final pede a vaga de processo pesado da FORJA.
Proteções da bancada de ataque: Host e Origin conferidos, corpo com teto, caminhos só dentro das pastas do VID&A,
nada de shell, nome de arquivo limpo, JSON conferido campo a campo.
"""
import base64
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from nucleo import composicao, corpus, criatividade, grafo, medir, motor, pecas, planejar, receita, trava  # noqa: E402
from nucleo import gerador  # noqa: E402  26/11 (Claude): movimento de verdade, grafo primeiro e Wan2.2 de reserva

PORTA = int(os.environ.get('VIDA_PORTA', '8784'))
DADOS = os.environ.get('VIDA_DADOS', r'E:\PROJETOS NERAEL\10 - VID&A (videos)')
PASTAS = {k: os.path.join(DADOS, v) for k, v in (('importados', 'importados'), ('saidas', 'saidas'), ('projetos', 'projetos'), ('medicoes', 'medicoes'))}
WEB = os.path.join(RAIZ, 'web')
LOGS = os.path.join(RAIZ, 'logs')
CONFIG = os.path.join(DADOS, 'config_vida.json')
LIMITE_CORPO = 300 * 1024 * 1024
LIMITE_JSON = 4 * 1024 * 1024
EXT_IMG = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
EXT_VID = ('.mp4', '.mov', '.webm', '.mkv', '.avi', '.m4v')
EXT_SOM = ('.mp3', '.wav', '.ogg', '.m4a', '.flac')
TIPOS = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.json': 'application/json; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
         '.webp': 'image/webp', '.bmp': 'image/bmp', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.mp4': 'video/mp4',
         '.webm': 'video/webm', '.mov': 'video/quicktime', '.m4v': 'video/mp4', '.mkv': 'video/x-matroska', '.wav': 'audio/wav',
         '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4', '.txt': 'text/plain; charset=utf-8'}
PADRAO_CONFIG = {'placa_de_video': True, 'qualidade_padrao': 'previa', 'teto_ram_gb': 4, 'limite_corte': 27, 'variacoes': 4,
                 'fps': 24, 'auto_fechar': True}

for p in list(PASTAS.values()) + [LOGS]:
    os.makedirs(p, exist_ok=True)


def log(*a):
    with open(os.path.join(LOGS, 'servidor.log'), 'a', encoding='utf-8') as f:
        f.write(dt.datetime.now().strftime('%d/%m %H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')


def ler_json(p, padrao=None):
    for c in (p, p + '.bak'):
        try:
            with open(c, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            continue
    return padrao


def gravar_json(p, obj):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(p):
        try:
            os.replace(p, p + '.bak')
        except OSError:
            pass
    os.replace(tmp, p)


def config():
    c = dict(PADRAO_CONFIG)
    c.update({k: v for k, v in (ler_json(CONFIG, {}) or {}).items() if k in PADRAO_CONFIG})
    return c


def permitidas():
    return [corpus.CORPUS] + list(PASTAS.values())


def dentro(caminho):
    """caminho real dentro das pastas do VID&A? Devolve o caminho real ou None."""
    if not isinstance(caminho, str) or not caminho or len(caminho) > 500 or '\x00' in caminho:
        return None
    real = os.path.realpath(caminho)
    for p in permitidas():
        rp = os.path.realpath(p)
        if real.lower().startswith(rp.lower() + os.sep):
            return real
    return None


def nome_limpo(nome, padrao='arquivo'):
    nome = os.path.basename(str(nome or ''))[:120]
    nome = re.sub(r'[^\w\-. ()À-ú]', '_', nome).strip(' .') or padrao
    if re.match(r'^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$', nome, re.I):
        nome = '_' + nome
    return nome


# ------------------------------------------------------------------ peças vivas
GRAFO = grafo.Grafo()
CRIATIVO = criatividade.Criativo()


def carregar_criatividade():
    n = 0
    for item in corpus.listar():
        if item['estudado']:
            e = corpus.carregar_estudo(item['id'])
            if e.get('receita'):
                n += CRIATIVO.aprender_receita(item['id'], e['receita'], e.get('composicao'), {'modo': item['modo']})
    return n


try:
    carregar_criatividade()
except Exception as ex:
    log('criatividade:', repr(ex))

# ------------------------------------------------------------------ fila de trabalhos (um por vez)
TRAB = {}
FILA = []
TRAB_LOCK = threading.Lock()
EVENTO = threading.Event()


def novo_trabalho(tipo, args, titulo):
    tid = uuid.uuid4().hex[:12]
    with TRAB_LOCK:
        pend = sum(1 for t in TRAB.values() if t['estado'] in ('na_fila', 'rodando'))
        if pend >= 30:
            raise ValueError('a fila já tem 30 trabalhos; espere terminar')
        TRAB[tid] = {'id': tid, 'tipo': tipo, 'titulo': titulo[:120], 'estado': 'na_fila', 'progresso': 0.0, 'criado': time.time(),
                     'resultado': None, 'erro': None, 'cancelar': False, 'aviso': None}
        FILA.append((tid, tipo, args))
    EVENTO.set()
    return tid


def proximo_numero():
    nums = [int(m.group(1)) for f in os.listdir(PASTAS['saidas']) for m in [re.match(r'^(\d{4})_', f)] if m]
    return (max(nums) + 1) if nums else 1


def _executar(tid, tipo, args):
    t = TRAB[tid]

    def prog(x):
        t['progresso'] = round(float(x), 3)

    def cancelar():
        return t['cancelar']

    if tipo == 'criar':
        plano = args['plano']
        cfg = config()
        os.environ['VIDA_GPU'] = '1' if cfg['placa_de_video'] else '0'
        pesado = plano.get('qualidade') == 'final'
        peguei = False
        if pesado:
            peguei, sit = trava.pegar(f"VID&A: {t['titulo']}")
            if not peguei:
                t['aviso'] = f"vaga pesada ocupada por {sit.get('dono')} ({sit.get('o_que', '')}): fiz em prévia 480p para não pesar o PC"
                plano = dict(plano, qualidade='previa')
        try:
            n = proximo_numero()
            base = f"{n:04d}_{nome_limpo(args.get('modo', 'criar'))}_{dt.datetime.now().strftime('%d%b_%H%M').lower()}"
            saida = os.path.join(PASTAS['saidas'], base + '.mp4')
            rel = motor.renderizar(plano, saida, permitidas(), prog, cancelar)
            ep = None
            try:
                ep = GRAFO.registrar_criacao(args.get('entrada', '')[:600] or f"modo {args.get('modo')}", saida, plano)
            except Exception as ex:
                rel['aviso_grafo'] = repr(ex)[:200]
            ficha = {'numero': n, 'arquivo': saida, 'modo': args.get('modo'), 'entrada': args.get('entrada', '')[:2000], 'plano': plano,
                     'relatorio': rel, 'episodio_gep': ep, 'criado': dt.datetime.now().isoformat(), 'nota': None, 'defeitos': [],
                     'origem': 'programa VID&A (fora do Nerael)', 'referencia': args.get('referencia')}
            if plano.get('cain_receipt'):
                try:
                    from nucleo import cain_edit
                    ficha['cain_receipt']=cain_edit.rendered(DADOS,plano,permitidas(),saida,rel)
                except (ValueError,OSError) as ex:
                    rel['aviso_cain']=str(ex)[:120]
            gravar_json(saida[:-4] + '.json', ficha)
            if t.get('aviso'):
                rel['aviso_vaga'] = t['aviso']
            return ficha
        finally:
            if peguei:
                trava.soltar()
    if tipo == 'gerar_modelo':
        # 26/11 (Claude, decisão do doug): grafo primeiro; se o grafo ainda não sabe o efeito, o Wan2.2 faz, com a vaga pesada.
        # A vaga é revezada (executor, fatias de tempo): aqui ESPERA ela ficar livre, sem derrubar quem está rodando.
        espera0 = time.time()
        while True:
            peguei, sit = trava.pegar(f"VID&A: movimento real ({t['titulo']})")
            if peguei:
                break
            if cancelar():
                raise InterruptedError('cancelado na espera da vaga')
            if time.time() - espera0 > 8 * 3600:
                raise RuntimeError(f"a vaga pesada ficou 8 h com {sit.get('dono')}; tente mais tarde")
            t['aviso'] = f"esperando a vaga pesada (agora com {sit.get('dono')}: {str(sit.get('o_que', ''))[:80]})"
            time.sleep(30)
        t['aviso'] = None
        try:
            n = proximo_numero()
            base = os.path.join(PASTAS['saidas'], f"{n:04d}_modelo_{dt.datetime.now().strftime('%d%b_%H%M').lower()}")
            ficha = gerador.fazer(GRAFO, args['pedido'], base, imagem=args.get('imagem'), regs=args.get('regs'), prog=prog,
                                  cancelar=cancelar, forcar=args.get('forcar'), renderizar=motor.renderizar, permitidas=permitidas())
            rg = ficha.get('regulagens') or {}
            ficha['numero'] = n
            ficha['relatorio'] = {'largura': rg.get('largura'), 'altura': rg.get('altura'), 'fps': rg.get('fps'),
                                  'duracao_s': round(rg.get('quadros', 0) / max(1, rg.get('fps', 24)), 2), 'qualidade': 'final',
                                  'placa_de_video': True, 'segundos': (ficha.get('motor') or {}).get('total_s'), 'som': False,
                                  'aviso': (ficha.get('decisao') or {}).get('motivo')}
            gravar_json(base + '.json', ficha)
            return ficha
        finally:
            trava.soltar()
    if tipo == 'estudar':
        r = corpus.estudar(args['id'], prog)
        rec = GRAFO.aprender_corpus(r) if GRAFO.ok else None
        CRIATIVO.aprender_receita(args['id'], r['receita'], r['comp'], r['ficha'])
        return {'resumo': r['resumo'], 'no_grafo': rec}
    if tipo == 'medir':
        cam = args['caminho']
        pasta = os.path.join(PASTAS['medicoes'], dt.datetime.now().strftime('%Y%m%d_%H%M%S_') + nome_limpo(os.path.basename(cam))[:40])
        os.makedirs(pasta, exist_ok=True)
        m = medir.medir(cam, pasta, progresso=prog)
        comp = composicao.ler(args.get('pedido', ''))
        rec = receita.receita(comp, m)
        gravar_json(os.path.join(pasta, 'receita.json'), rec)
        return {'pasta': pasta, 'medidas': {k: m[k] for k in ('duracao_s', 'proporcao', 'fps', 'cenas', 'trocas_escondidas_s', 'ritmo', 'dissolver', 'desenhos_por_segundo')},
                'som': {k: v for k, v in (m.get('som') or {}).items() if k != 'envelope'}, 'receita': rec}
    raise ValueError('tipo de trabalho desconhecido')


def trabalhador():
    while True:
        EVENTO.wait(2)
        EVENTO.clear()
        while True:
            with TRAB_LOCK:
                if not FILA:
                    break
                tid, tipo, args = FILA.pop(0)
            t = TRAB.get(tid)
            if not t or t['cancelar']:
                if t:
                    t['estado'] = 'cancelado'
                continue
            t['estado'], t['inicio'] = 'rodando', time.time()
            try:
                t['resultado'] = _executar(tid, tipo, args)
                t['estado'] = 'pronto'
            except InterruptedError:
                t['estado'] = 'cancelado'
            except Exception as ex:
                t['estado'], t['erro'] = 'erro', f'{type(ex).__name__}: {ex}'[:500]
                log('trabalho', tid, tipo, traceback.format_exc()[-1500:])
            t['fim'] = time.time()
            t['progresso'] = 1.0 if t['estado'] == 'pronto' else t['progresso']


threading.Thread(target=trabalhador, daemon=True).start()

# ------------------------------------------------------------------ hardware
_HW = {'t': 0, 'v': {}}


def hardware():
    if time.time() - _HW['t'] < 8:
        return _HW['v']
    import psutil
    vm = psutil.virtual_memory()
    v = {'ram_livre_gb': round(vm.available / 2 ** 30, 1), 'ram_total_gb': round(vm.total / 2 ** 30, 1), 'nucleos': psutil.cpu_count(),
         'cpu_uso': psutil.cpu_percent(interval=None), 'placa': None, 'nvenc': motor.nvenc_ok()}
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.used,utilization.gpu', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=5, creationflags=motor.SEM_JANELA)
        if r.returncode == 0 and r.stdout.strip():
            nome, tot, uso, util = [x.strip() for x in r.stdout.strip().splitlines()[0].split(',')]
            v['placa'] = {'nome': nome, 'mem_total_mb': int(tot), 'mem_usada_mb': int(uso), 'uso_pct': int(util)}
    except Exception:
        pass
    avisos = []
    if v['ram_livre_gb'] < 3:
        avisos.append(f"RAM livre só {v['ram_livre_gb']} GB: o VID&A faz prévias leves e espera para o vídeo final")
    if v['placa'] and v['placa']['mem_usada_mb'] > 0.9 * v['placa']['mem_total_mb']:
        avisos.append('placa de vídeo quase cheia (outro programa usando): o VID&A codifica no processador')
    if not v['nvenc']:
        avisos.append('codificação pela placa de vídeo indisponível agora: usando o processador (mais lento)')
    v['avisos'] = avisos
    _HW.update(t=time.time(), v=v)
    return v


# ------------------------------------------------------------------ saídas e avaliação às cegas
def saidas():
    out = []
    for f in sorted(os.listdir(PASTAS['saidas'])):
        if f.endswith('.json') and re.match(r'^\d{4}_', f):
            j = ler_json(os.path.join(PASTAS['saidas'], f), None)
            if j and os.path.exists(j.get('arquivo', '')):
                out.append(j)
    return out


def lote_cego(n=5):
    sem = [s for s in saidas() if s.get('nota') is None]
    random.shuffle(sem)
    lote = sem[:n]
    letras = 'ABCDEFGH'
    return [{'codigo': letras[i], 'numero': s['numero'], 'arquivo': s['arquivo']} for i, s in enumerate(lote)]


# ------------------------------------------------------------------ HTTP
class H(BaseHTTPRequestHandler):
    server_version = 'VIDA/1'

    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get('Host') or '').split(':')[0]
        if host not in ('127.0.0.1', 'localhost'):
            return False
        orig = self.headers.get('Origin')
        if orig and not re.match(r'^https?://(127\.0\.0\.1|localhost)(:\d+)?$', orig):
            return False
        return True

    def _resp(self, cod, corpo, tipo='application/json; charset=utf-8', extra=None):
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo, ensure_ascii=False, default=str).encode('utf-8')
        elif isinstance(corpo, str):
            corpo = corpo.encode('utf-8')
        self.send_response(cod)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(corpo)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            try:
                self.wfile.write(corpo)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _erro(self, cod, msg):
        self._resp(cod, {'ok': False, 'erro': msg})

    def _corpo_json(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n < 0 or n > LIMITE_JSON:
            raise ValueError('pedido grande demais')
        dados = self.rfile.read(n) if n else b'{}'
        obj = json.loads(dados.decode('utf-8') or '{}')
        if not isinstance(obj, dict):
            raise ValueError('esperava um objeto JSON')
        return obj

    # ------------------------------------------------ GET
    def do_GET(self):
        if not self._host_ok():
            return self._erro(403, 'acesso só pelo próprio PC')
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == '/' or u.path == '/index.html':
                return self._arquivo(os.path.join(WEB, 'index.html'))
            if u.path.startswith('/web/'):
                return self._arquivo(os.path.realpath(os.path.join(WEB, unquote(u.path[5:]))), raiz=WEB)
            if u.path == '/arquivo':
                real = dentro(q.get('c', ''))
                if not real or not os.path.isfile(real):
                    return self._erro(404, 'arquivo fora das pastas do VID&A ou inexistente')
                return self._arquivo(real, raiz=None, intervalo=True)
            if u.path == '/api/estado':
                return self._resp(200, self.estado())
            if u.path == '/api/corpus':
                return self._resp(200, {'ok': True, 'corpus': corpus.listar(), 'pasta': corpus.CORPUS})
            if u.path == '/api/corpus/estudo':
                id_ = q.get('id', '')
                e = corpus.carregar_estudo(id_)
                d = corpus.pasta(id_)
                ped = open(os.path.join(d, 'pedido.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(d, 'pedido.txt')) else ''
                med = ler_json(os.path.join(d, 'estudo', 'medidas.json'), {}) or {}
                return self._resp(200, {'ok': True, 'estudo': e, 'pedido': ped[:20000], 'pasta': d,
                                        'cenas': med.get('cenas', []), 'trocas': med.get('trocas_escondidas_s', []),
                                        'luz': med.get('luz_serie', []), 'dif': med.get('dif_serie', []),
                                        'fotos': corpus.fotos_de(id_), 'video': os.path.join(d, 'resultado.mp4'),
                                        'ficha': ler_json(os.path.join(d, 'ficha.json'), {})})
            if u.path == '/api/trabalho':
                t = TRAB.get(q.get('id', ''))
                if not t:
                    return self._erro(404, 'trabalho não existe')
                return self._resp(200, {'ok': True, 'trabalho': {k: v for k, v in t.items() if k != 'cancelar'}})
            if u.path == '/api/fila':
                with TRAB_LOCK:
                    lst = sorted(TRAB.values(), key=lambda t: -t['criado'])[:40]
                return self._resp(200, {'ok': True, 'fila': [{k: v for k, v in t.items() if k not in ('cancelar', 'resultado')} | {'tem_resultado': bool(t['resultado'])} for t in lst]})
            if u.path == '/api/saidas':
                return self._resp(200, {'ok': True, 'saidas': saidas()[-60:][::-1]})
            if u.path == '/api/avaliar/lote':
                return self._resp(200, {'ok': True, 'lote': lote_cego(int(q.get('n', 5)) if q.get('n', '5').isdigit() else 5)})
            if u.path == '/api/grafo':
                r = GRAFO.resumo() if GRAFO.ok else {'erro': GRAFO.erro}
                return self._resp(200, {'ok': GRAFO.ok, 'resumo': r, 'pesos': GRAFO.pesos() if GRAFO.ok else {},
                                        'sequencias': GRAFO.sequencias()[:200] if GRAFO.ok else [], 'criatividade': CRIATIVO.estado()})
            if u.path == '/api/config':
                return self._resp(200, {'ok': True, 'config': config(), 'padrao': PADRAO_CONFIG})
            if u.path == '/api/importados':
                fs = sorted(os.listdir(PASTAS['importados']), key=lambda f: -os.path.getmtime(os.path.join(PASTAS['importados'], f)))
                return self._resp(200, {'ok': True, 'arquivos': [{'nome': f, 'caminho': os.path.join(PASTAS['importados'], f),
                                                                  'tipo': 'imagem' if f.lower().endswith(EXT_IMG) else 'video' if f.lower().endswith(EXT_VID) else 'som' if f.lower().endswith(EXT_SOM) else 'outro',
                                                                  'kb': os.path.getsize(os.path.join(PASTAS['importados'], f)) // 1024}
                                                                 for f in fs if not f.endswith('.json')][:300]})
            return self._erro(404, 'não existe')
        except ValueError as ex:
            return self._erro(400, str(ex))
        except Exception as ex:
            log('GET', u.path, traceback.format_exc()[-1500:])
            return self._erro(500, f'{type(ex).__name__}: {ex}'[:300])

    def do_HEAD(self):
        return self.do_GET()

    def _arquivo(self, real, raiz=WEB, intervalo=False):
        if raiz and not os.path.realpath(real).lower().startswith(os.path.realpath(raiz).lower() + os.sep) and os.path.realpath(real) != os.path.realpath(os.path.join(WEB, 'index.html')):
            return self._erro(403, 'fora da pasta')
        if not os.path.isfile(real):
            return self._erro(404, 'não existe')
        ext = os.path.splitext(real)[1].lower()
        tipo = TIPOS.get(ext, 'application/octet-stream')
        tam = os.path.getsize(real)
        rng = self.headers.get('Range') if intervalo else None
        if rng:
            m = re.match(r'bytes=(\d*)-(\d*)$', rng.strip())
            if m:
                a = int(m.group(1)) if m.group(1) else max(0, tam - int(m.group(2) or 0))
                b = int(m.group(2)) if m.group(1) and m.group(2) else tam - 1
                b = min(b, tam - 1, a + 8 * 1024 * 1024)
                if a > b or a >= tam:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{tam}')
                    self.end_headers()
                    return
                with open(real, 'rb') as f:
                    f.seek(a)
                    dados = f.read(b - a + 1)
                return self._resp(206, dados, tipo, {'Content-Range': f'bytes {a}-{b}/{tam}', 'Accept-Ranges': 'bytes'})
        if tam > 64 * 1024 * 1024:
            with open(real, 'rb') as f:
                dados = f.read(8 * 1024 * 1024)
            return self._resp(206, dados, tipo, {'Content-Range': f'bytes 0-{len(dados) - 1}/{tam}', 'Accept-Ranges': 'bytes'})
        with open(real, 'rb') as f:
            return self._resp(200, f.read(), tipo, {'Accept-Ranges': 'bytes'})

    def estado(self):
        return {'ok': True, 'pecas': pecas.estado(), 'grafo': {'ok': GRAFO.ok, 'erro': GRAFO.erro, 'arquivo': GRAFO.caminho},
                'criatividade': CRIATIVO.estado(), 'hardware': hardware(), 'vaga_pesada': trava.situacao(),
                'pastas': PASTAS, 'corpus': corpus.CORPUS, 'versao': grafo.VERSAO,
                'fila': sum(1 for t in TRAB.values() if t['estado'] in ('na_fila', 'rodando'))}

    # ------------------------------------------------ POST
    def do_POST(self):
        if not self._host_ok():
            return self._erro(403, 'acesso só pelo próprio PC')
        u = urlparse(self.path)
        try:
            if u.path == '/api/importar':
                return self.importar()
            b = self._corpo_json()
            if u.path == '/api/planejar':
                fotos = [dentro(f) for f in (b.get('fotos') or [])[:60] if isinstance(f, str)]
                if any(f is None for f in fotos):
                    return self._erro(400, 'foto fora das pastas do VID&A')
                pesos = GRAFO.pesos() if GRAFO.ok else {}
                r = planejar.planejar(str(b.get('pedido', ''))[:20000], fotos, pesos, CRIATIVO, b.get('formato') if isinstance(b.get('formato'), dict) else None)
                return self._resp(200, {'ok': True, **r})
            if u.path == '/api/ler_pedido':
                return self._resp(200, {'ok': True, 'composicao': composicao.ler(str(b.get('pedido', ''))[:60000])})
            if u.path == '/api/criar':
                plano = b.get('plano')
                motor.validar(plano, permitidas())              # erro já aparece aqui, antes da fila
                tid = novo_trabalho('criar', {'plano': plano, 'entrada': str(b.get('entrada', ''))[:2000], 'modo': str(b.get('modo', 'criar'))[:30],
                                              'referencia': str(b.get('referencia', ''))[:60]}, str(b.get('titulo') or b.get('modo') or 'vídeo'))
                return self._resp(200, {'ok': True, 'trabalho': tid})
            if u.path == '/api/gerar_modelo':
                # 26/11 (Claude): pedido em texto -> vídeo de verdade; com "imagem", anima a foto. Grafo primeiro, Wan2.2 de reserva.
                pedido = str(b.get('pedido', '')).strip()[:1200]
                img = b.get('imagem')
                if img:
                    img = dentro(img)
                    if not img or not img.lower().endswith(EXT_IMG) or not os.path.isfile(img):
                        return self._erro(400, 'foto fora das pastas do VID&A (importe a foto antes)')
                if not pedido and not img:
                    return self._erro(400, 'escreva o que quer ver (ex.: uma criança correndo)')
                if not pedido:
                    pedido = 'a foto ganha vida com um movimento natural e suave'
                regs = {k: b[k] for k in ('formato', 'quadros', 'passos', 'guia', 'semente') if k in b}
                if 'formato' in regs and regs['formato'] not in gerador.FORMATOS:
                    return self._erro(400, 'formato: ' + ', '.join(gerador.FORMATOS))
                for k, a, z in (('quadros', 17, 121), ('passos', 4, 60), ('guia', 1.0, 10.0), ('semente', 0, 2 ** 31 - 1)):
                    if k in regs:
                        v = regs[k]
                        if not isinstance(v, (int, float)) or isinstance(v, bool) or not a <= v <= z:
                            return self._erro(400, f'{k} fora da faixa {a} a {z}')
                if 'quadros' in regs:
                    regs['quadros'] = int(regs['quadros']) // 4 * 4 + 1
                forcar = b.get('forcar') if b.get('forcar') in ('grafo', 'modelo') else None
                tid = novo_trabalho('gerar_modelo', {'pedido': pedido, 'imagem': img, 'regs': regs, 'forcar': forcar},
                                    ('animar foto: ' if img else 'movimento real: ') + pedido[:80])
                return self._resp(200, {'ok': True, 'trabalho': tid, 'efeito': gerador.efeito_do_pedido(pedido, 'i2v' if img else 't2v'),
                                        'decisao': gerador.decidir(GRAFO, gerador.efeito_do_pedido(pedido, 'i2v' if img else 't2v')[0], forcar) if GRAFO.ok else None})
            if u.path == '/api/variacoes':
                plano = motor.validar(b.get('plano'), permitidas())
                n = max(1, min(int(b.get('n') or config()['variacoes']), 8))
                seqs = CRIATIVO.sequencias(len(plano['cenas']), quantas=n)
                out = []
                seen_variacoes = {json.dumps(plano,sort_keys=True)}
                for s in seqs:
                    p2 = json.loads(json.dumps(b.get('plano')))
                    for c, pc in zip(p2['cenas'], s['pecas']):
                        c['camera'] = pc['camera']
                        c['transicao'] = pc['transicao']
                    p2['cenas'][0]['transicao'] = 'corte'
                    check=motor.validar(p2,permitidas())
                    signature=json.dumps(check,sort_keys=True)
                    if signature in seen_variacoes:continue
                    seen_variacoes.add(signature)
                    out.append({'plano': p2, 'novidade': s['novidade'], 'pecas': s['pecas'], 'tipo': 'hipótese da criatividade'})
                if len(out) < n:
                    try:
                        from nucleo import cain_edit
                        out.extend(cain_edit.alternatives(DADOS,b.get('plano'),permitidas(),out,n-len(out)))
                    except (ValueError, OSError, subprocess.SubprocessError) as ex:
                        log('CAIN R24 indisponível:',str(ex)[:100])
                return self._resp(200, {'ok': True, 'variacoes': out, 'criatividade': CRIATIVO.estado()})
            if u.path == '/api/replicar':
                id_ = str(b.get('id', ''))
                e = corpus.carregar_estudo(id_)
                if not e.get('receita'):
                    return self._erro(400, 'este vídeo ainda não foi estudado')
                fotos = [dentro(f) for f in (b.get('fotos') or []) if isinstance(f, str)]
                if any(f is None for f in fotos):
                    return self._erro(400, 'foto fora das pastas do VID&A')
                usou_ref = False
                if not fotos:
                    fotos, usou_ref = corpus.fotos_de(id_), True
                comp = e.get('composicao') or {}
                papel = {k: v.get('papel') for k, v in (comp.get('referencias') or {}).items()}
                # réplica: cada peça usa a foto do mesmo @imageN pedido naquele trecho, quando existe
                pecas_r = e['receita']
                fotos_por_peca = []
                for i, p in enumerate(pecas_r):
                    esc = None
                    for r in (p.get('refs', []) if usou_ref else []):     # fotos SUAS entram na ordem que você escolheu
                        m = re.match(r'@image(\d+)', r)
                        if m and papel.get(r) not in ('cenario', 'identidade') and int(m.group(1)) <= len(fotos):
                            esc = fotos[int(m.group(1)) - 1]
                            break
                    fotos_por_peca.append(esc or fotos[i % len(fotos)] if fotos else None)
                f = receita.proporcao_para_tamanho(((e.get('resumo') or {}).get('medido') or {}).get('proporcao') or comp.get('formato', {}).get('proporcao') or '9:16')
                plano = receita.plano_da_receita(pecas_r, [], dict(f, fps=24), {'sfx': ['whoosh'] + (['clique'] if 'sfx' in comp.get('som', {}) else [])})
                cen_ref = None
                if usou_ref:          # a foto com papel "cenário" vira o fundo fixo de todas as cenas (como o quarto gótico do ventilador)
                    for k, v in papel.items():
                        m = re.match(r'@image(\d+)', k)
                        if v == 'cenario' and m and int(m.group(1)) <= len(fotos):
                            cen_ref = fotos[int(m.group(1)) - 1]
                            break
                cen_user = dentro(b.get('cenario')) if b.get('cenario') else None
                for c, ft in zip(plano['cenas'], fotos_por_peca):
                    c['imagem'] = ft
                    if cen_user or (cen_ref and ft != cen_ref):
                        c['cenario'] = cen_user or cen_ref
                plano['qualidade'] = 'previa'
                return self._resp(200, {'ok': True, 'plano': plano, 'receita': pecas_r, 'usou_fotos_da_referencia': usou_ref,
                                        'aviso': 'Sem fotos suas, usei as fotos de referência do próprio vídeo, só para estudo.' if usou_ref else ''})
            if u.path == '/api/misturar':
                return self._resp(200, {'ok': True, 'mistura': CRIATIVO.misturar(str(b.get('a', '')), str(b.get('b', '')))})
            if u.path == '/api/corpus/estudar':
                corpus.pasta(str(b.get('id', '')))
                return self._resp(200, {'ok': True, 'trabalho': novo_trabalho('estudar', {'id': str(b['id'])}, 'estudar ' + str(b['id']))})
            if u.path == '/api/medir':
                real = dentro(b.get('caminho', ''))
                if not real or not real.lower().endswith(EXT_VID) or not os.path.isfile(real):
                    return self._erro(400, 'escolha um vídeo importado')
                return self._resp(200, {'ok': True, 'trabalho': novo_trabalho('medir', {'caminho': real, 'pedido': str(b.get('pedido', ''))[:20000]}, 'medir ' + os.path.basename(real))})
            if u.path == '/api/cancelar':
                t = TRAB.get(str(b.get('id', '')))
                if not t:
                    return self._erro(404, 'trabalho não existe')
                t['cancelar'] = True
                return self._resp(200, {'ok': True})
            if u.path == '/api/avaliar':
                num = b.get('numero')
                if not isinstance(num, int) or isinstance(num, bool):
                    return self._erro(400, 'número da saída inválido')
                nota = b.get('nota')
                if not isinstance(nota, (int, float)) or isinstance(nota, bool) or not 0 <= nota <= 10:
                    return self._erro(400, 'nota de 0 a 10')
                defe = [re.sub(r'[^\w ]', '', str(d))[:40] for d in (b.get('defeitos') or [])[:10] if str(d).strip()]
                alvo = next((s for s in saidas() if s['numero'] == num), None)
                if not alvo:
                    return self._erro(404, 'saída não existe')
                alvo['nota'], alvo['defeitos'] = nota, defe
                alvo['comentario'] = str(b.get('texto', ''))[:600]
                alvo['avaliado'] = dt.datetime.now().isoformat()
                gravar_json(alvo['arquivo'][:-4] + '.json', alvo)
                if alvo.get('cain_receipt'):
                    from nucleo import cain_edit
                    cain_edit.feedback(DADOS,alvo['cain_receipt'],nota)
                if alvo.get('episodio_gep') and GRAFO.ok:
                    GRAFO.avaliar(alvo['episodio_gep'], nota / 10, alvo['comentario'], defe)
                return self._resp(200, {'ok': True, 'revelado': {'numero': num, 'modo': alvo.get('modo'), 'plano': alvo.get('plano')}})
            if u.path == '/api/avaliacoes/salvar':
                # regra do doug (16/11): toda página de avaliação salva ARQUIVO em Downloads, não só na área de transferência
                itens = b.get('itens')
                if not isinstance(itens, list) or len(itens) > 500:
                    return self._erro(400, 'lista de avaliações inválida')
                limpos = [{'numero': i.get('numero'), 'codigo': str(i.get('codigo', ''))[:4], 'nota': i.get('nota'), 'defeitos': [str(d)[:40] for d in (i.get('defeitos') or [])[:10]],
                           'comentario': str(i.get('comentario', ''))[:600], 'modo': str(i.get('modo', ''))[:40], 'quando': str(i.get('quando', ''))[:30]}
                          for i in itens if isinstance(i, dict)]
                pasta = os.path.join(os.path.expanduser('~'), 'Downloads') if os.environ.get('VIDA_TESTE') != '1' else PASTAS['saidas']
                arq = os.path.join(pasta, 'VIDA_avaliacoes_' + dt.datetime.now().strftime('%Y%m%d_%H%M%S') + '.json')
                gravar_json(arq, {'programa': 'VID&A', 'gravado': dt.datetime.now().isoformat(), 'itens': limpos})
                return self._resp(200, {'ok': True, 'arquivo': arq, 'itens': len(limpos)})
            if u.path == '/api/config':
                c = config()
                for k, v in (b.get('config') or {}).items():
                    if k in PADRAO_CONFIG and type(v) is type(PADRAO_CONFIG[k]):
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            v = max(0, min(v, 64))
                        if k == 'qualidade_padrao' and v not in ('previa', 'final'):
                            continue
                        c[k] = v
                gravar_json(CONFIG, c)
                return self._resp(200, {'ok': True, 'config': c})
            if u.path == '/api/abrir_pasta':
                qual = b.get('qual')
                alvo = PASTAS.get(qual) or (corpus.CORPUS if qual == 'corpus' else None)
                if not alvo:
                    return self._erro(400, 'pasta desconhecida')
                if os.environ.get('VIDA_TESTE') != '1':
                    os.startfile(alvo)
                return self._resp(200, {'ok': True, 'pasta': alvo})
            if u.path == '/api/desligar':
                self._resp(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
                return
            return self._erro(404, 'não existe')
        except motor.ErroPlano as ex:
            return self._erro(400, str(ex))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as ex:
            return self._erro(400, f'{type(ex).__name__}: {ex}'[:300])
        except Exception as ex:
            log('POST', u.path, traceback.format_exc()[-1500:])
            return self._erro(500, f'{type(ex).__name__}: {ex}'[:300])

    def importar(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0:
            return self._erro(400, 'arquivo vazio')
        if n > LIMITE_CORPO:
            return self._erro(413, 'arquivo maior que 300 MB')
        nome = nome_limpo(unquote(self.headers.get('X-Nome') or 'arquivo'))
        ext = os.path.splitext(nome)[1].lower()
        if ext not in EXT_IMG + EXT_VID + EXT_SOM:
            return self._erro(400, 'tipo de arquivo não aceito (fotos, vídeos e sons)')
        destino = os.path.join(PASTAS['importados'], nome)
        base, e = os.path.splitext(destino)
        k = 1
        while os.path.exists(destino):
            destino = f'{base}_{k}{e}'
            k += 1
        tmp = destino + '.parte'
        lido = 0
        with open(tmp, 'wb') as f:
            while lido < n:
                bloco = self.rfile.read(min(1 << 20, n - lido))
                if not bloco:
                    break
                f.write(bloco)
                lido += len(bloco)
        if lido != n:
            os.remove(tmp)
            return self._erro(400, 'envio incompleto')
        info = {'nome': os.path.basename(destino), 'caminho': destino, 'kb': n // 1024}
        if ext in EXT_IMG:
            import cv2
            import numpy as np
            img = cv2.imdecode(np.fromfile(tmp, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                os.remove(tmp)
                return self._erro(400, 'não é uma imagem válida')
            info.update(largura=img.shape[1], altura=img.shape[0], tipo='imagem')
        elif ext in EXT_VID:
            import cv2
            cap = cv2.VideoCapture(tmp)
            ok = cap.isOpened() and cap.read()[0]
            info.update(largura=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), altura=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                        fps=round(cap.get(cv2.CAP_PROP_FPS) or 0, 2), quadros=int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0), tipo='video')
            cap.release()
            if not ok:
                os.remove(tmp)
                return self._erro(400, 'não é um vídeo que eu consiga ler')
        else:
            info['tipo'] = 'som'
        os.replace(tmp, destino)
        gravar_json(destino + '.json', {**info, 'origem': str(self.headers.get('X-Origem') or 'não informada')[:200],
                                        'importado': dt.datetime.now().isoformat()})
        return self._resp(200, {'ok': True, **info})


def main():
    srv = ThreadingHTTPServer(('127.0.0.1', PORTA), H)
    srv.daemon_threads = True
    log('no ar na porta', PORTA, 'pid', os.getpid())
    print(f'VID&A no ar: http://127.0.0.1:{PORTA}/', flush=True)
    try:
        srv.serve_forever()
    finally:
        trava.soltar()


if __name__ == '__main__':
    main()
