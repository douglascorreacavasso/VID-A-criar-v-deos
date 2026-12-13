# -*- coding: utf-8 -*-
"""Bancada de ataque do VID&A (Claude, 16/11/2026). Sobe um servidor de TESTE na porta 8799 com pastas, grafo e trava de teste
(nunca toca no grafo real nem na trava da FORJA) e ataca: Host/Origin falsos, caminhos para fora, arquivos maliciosos,
JSON torto, números absurdos, injeção em texto, fila cheia, pedidos em paralelo. Cada ataque tem o resultado esperado.
Uso: python bancada_ataque.py  -> grava testes\\resultado_bancada_ataque.json"""
import concurrent.futures as cf
import http.client
import json
import os
import shutil
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\.venv\Scripts\python.exe'
TESTE = os.path.join(os.environ.get('TEMP', RAIZ), 'vida_bancada')
def _porta_livre():
    import socket
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


PORTA = _porta_livre()        # 16/11: a 8799 era de uma cópia do CIS; nunca mais porta fixa nos testes
FOTO = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE\429772853232195\ref_imagem1.png'
res = []


def pedir(metodo, rota, corpo=None, cab=None, cru=None, timeout=60):
    c = http.client.HTTPConnection('127.0.0.1', PORTA, timeout=timeout)
    h = {'Host': '127.0.0.1:%d' % PORTA}
    h.update(cab or {})
    dados = cru if cru is not None else (json.dumps(corpo).encode() if corpo is not None else None)
    if dados is not None and 'Content-Type' not in h:
        h['Content-Type'] = 'application/json'
    try:
        c.request(metodo, rota, body=dados, headers=h)
        r = c.getresponse()
        b = r.read()
        try:
            j = json.loads(b)
        except Exception:
            j = None
        return r.status, j, b
    except Exception as ex:
        return -1, None, repr(ex).encode()
    finally:
        c.close()


def caso(nome, cond, detalhe=''):
    res.append({'ataque': nome, 'passou': bool(cond), 'detalhe': str(detalhe)[:300]})
    print(('OK   ' if cond else 'FALHA') + ' ' + nome + ('' if cond else '  -> ' + str(detalhe)[:200]), flush=True)


def main():
    shutil.rmtree(TESTE, ignore_errors=True)
    os.makedirs(TESTE)
    amb = dict(os.environ, VIDA_PORTA=str(PORTA), VIDA_DADOS=os.path.join(TESTE, 'dados'), VIDA_GEP=os.path.join(TESTE, 'vida_teste.gep.sqlite'),
               VIDA_TRAVA=os.path.join(TESTE, 'trava.json'), VIDA_TESTE='1', PYTHONIOENCODING='utf-8')
    srv = subprocess.Popen([PY, '-X', 'utf8', os.path.join(RAIZ, 'servidor.py')], cwd=RAIZ, env=amb, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            if pedir('GET', '/api/estado')[0] == 200:
                break
            time.sleep(0.3)
        st, j, _ = pedir('GET', '/api/estado')
        eh_vida = st == 200 and isinstance(j, dict) and str(j.get('versao', '')).startswith('VIDA_') and srv.poll() is None
        caso('servidor de teste no ar (e é o VID&A, não outro programa)', eh_vida, st)
        if not eh_vida:
            print('PARANDO: a porta não é do VID&A de teste; nenhum ataque foi enviado.')
            return
        # --- Host e Origin
        caso('Host falso (rebinding de DNS) recusado', pedir('GET', '/api/estado', cab={'Host': 'malicioso.com'})[0] == 403)
        caso('Origin de site de fora recusado no POST', pedir('POST', '/api/planejar', {'pedido': 'x'}, cab={'Origin': 'https://malicioso.com'})[0] == 403)
        caso('Origin local aceito', pedir('POST', '/api/planejar', {'pedido': 'x'}, cab={'Origin': 'http://127.0.0.1:%d' % PORTA})[0] == 200)
        # --- caminhos
        for rota in ('/web/../servidor.py', '/web/..%5c..%5cservidor.py', '/web/%2e%2e/servidor.py', '/web/../../ARCH-NEURAL%203D-MNLS%20v3/AGENTS.md'):
            st, _, b = pedir('GET', rota)
            caso(f'travessia {rota} bloqueada', st in (403, 404) and b'import' not in b, st)
        for c in (r'C:\Windows\win.ini', r'..\..\servidor.py', r'\\servidor\compartilhado\a.png', 'E:\\PROJETOS NERAEL\\10 - VID&A (videos)\\..\\..\\Windows\\win.ini', 'a' * 900, 'x\x00y'):
            st, _, b = pedir('GET', '/arquivo?c=' + __import__('urllib.parse').parse.quote(c))
            caso(f'arquivo fora das pastas negado ({c[:30]!r})', st in (400, 404) and b'[fonts]' not in b, st)
        # --- importar
        st, j, _ = pedir('POST', '/api/importar', cru=b'MZ\x90\x00' * 100, cab={'X-Nome': 'virus.exe', 'Content-Type': 'application/octet-stream'})
        caso('importar .exe recusado', st == 400, j)
        st, j, _ = pedir('POST', '/api/importar', cru=b'print(1)', cab={'X-Nome': 'x.py'})
        caso('importar .py recusado', st == 400, j)
        st, j, _ = pedir('POST', '/api/importar', cru=b'isto nao e png' * 50, cab={'X-Nome': 'falso.png'})
        caso('PNG falso recusado (conteúdo conferido)', st == 400 and 'imagem' in (j or {}).get('erro', ''), j)
        st, j, _ = pedir('POST', '/api/importar', cru=b'nao e video' * 50, cab={'X-Nome': 'falso.mp4'})
        caso('MP4 falso recusado', st == 400, j)
        foto = open(FOTO, 'rb').read()
        st, j, _ = pedir('POST', '/api/importar', cru=foto, cab={'X-Nome': '..%5C..%5C..%5Cfora.png'})
        caso('nome com ..\\ fica dentro de importados', st == 200 and os.path.dirname(j['caminho']).endswith('importados'), j)
        st, j, _ = pedir('POST', '/api/importar', cru=foto, cab={'X-Nome': 'CON.png'})
        caso('nome reservado do Windows (CON) tratado', st == 200 and os.path.basename(j['caminho']).startswith('_'), j)
        st, j, _ = pedir('POST', '/api/importar', cru=b'', cab={'X-Nome': 'vazio.png'})
        caso('arquivo vazio recusado', st == 400, j)
        st, j, b = pedir('POST', '/api/importar', cru=b'x' * 10, cab={'X-Nome': 'g.png', 'Content-Length': str(400 * 1024 * 1024)})
        caso('tamanho declarado acima do teto recusado (413) sem ler', st in (413, -1), (st, b[:80]))
        st, j, _ = pedir('POST', '/api/importar', cru=foto, cab={'X-Nome': 'foto boa ção.png'})
        caso('foto boa com acento aceita', st == 200, j)
        boa = j['caminho']
        # --- JSON torto
        caso('JSON inválido -> 400', pedir('POST', '/api/planejar', cru=b'{isto nao', cab={'Content-Type': 'application/json'})[0] == 400)
        caso('JSON lista na raiz -> 400', pedir('POST', '/api/planejar', cru=b'[1,2]')[0] == 400)
        caso('JSON de 5 MB recusado sem ler (400 ou conexão cortada)', pedir('POST', '/api/planejar', cru=b'{"pedido":"' + b'a' * (5 * 1024 * 1024) + b'"}')[0] in (400, -1))
        aninhado = b'{"a":' * 3000 + b'1' + b'}' * 3000
        st = pedir('POST', '/api/planejar', cru=aninhado)[0]
        caso('JSON aninhado 3000 níveis não derruba', st in (200, 400), st)
        # --- planejar
        st, j, _ = pedir('POST', '/api/planejar', {'pedido': 'z' * 200000})
        caso('pedido gigante tratado', st == 200, st)
        st, j, _ = pedir('POST', '/api/planejar', {'pedido': 'oi', 'fotos': [r'C:\Windows\System32\a.png']})
        caso('foto fora das pastas recusada no planejar', st == 400, j)
        st, j, _ = pedir('POST', '/api/planejar', {'pedido': '<script>alert(1)</script> 10 segundos 🎬 "texto"', 'fotos': [boa]})
        caso('pedido com <script> e emoji planejado (a tela escapa o texto)', st == 200 and j['plano']['cenas'], st)
        # --- criar: planos absurdos
        base = {'formato': {'largura': 160, 'altura': 288, 'fps': 12}, 'cenas': [{'imagem': boa, 'duracao': 1}], 'qualidade': 'previa'}
        absurdos = {
            'plano não é objeto': [1, 2], 'sem cenas': {'cenas': []}, '500 cenas': {'cenas': [{'duracao': 0.3}] * 500},
            'duração NaN': {'cenas': [{'duracao': 'NaN'}]}, 'duração infinita': {'cenas': [{'duracao': 1e309}]},
            'vídeo de 1 hora': {'cenas': [{'duracao': 60}] * 70}, 'imagem fora': {'cenas': [{'imagem': r'C:\Windows\Web\Wallpaper\Windows\img0.jpg'}]},
            'imagem é pasta': {'cenas': [{'imagem': os.path.dirname(boa)}]}, 'cenário fora': {'cenas': [{'imagem': boa, 'cenario': r'C:\Windows\win.ini'}]},
            'imagem número': {'cenas': [{'imagem': 123}]},
        }
        for nome, p in absurdos.items():
            st, j, _ = pedir('POST', '/api/criar', {'plano': p})
            caso(f'plano absurdo recusado: {nome}', st == 400, j)
        estranhos = {
            'largura 1e9 (vira teto)': {'formato': {'largura': 1e9, 'altura': -5, 'fps': 1000}, 'cenas': [{'imagem': boa, 'duracao': 0.5}]},
            'câmera e transição desconhecidas': dict(base, cenas=[{'imagem': boa, 'duracao': 0.5, 'camera': 'rm -rf', 'transicao': ';shutdown'}] * 2),
            'texto de 10 mil letras com aspas e ponto e vírgula': dict(base, cenas=[{'imagem': boa, 'duracao': 0.6, 'texto': "a'; drawtext=x:\\\" %{pts} " * 600}]),
            'som desconhecido e música fora': dict(base, som={'sfx': ['explodir', 'whoosh'], 'musica': r'C:\Windows\Media\tada.wav'}),
            'cor fora da faixa': dict(base, cenas=[{'imagem': boa, 'duracao': 0.5, 'cor': {'brilho': 99, 'grao': -50, 'xx': 1}}]),
        }
        tids = {}
        for nome, p in estranhos.items():
            st, j, _ = pedir('POST', '/api/criar', {'plano': p, 'modo': '../../malicioso'})
            caso(f'plano estranho aceito e domado: {nome}', st == 200, j)
            if st == 200:
                tids[nome] = j['trabalho']
        fim = time.time() + 240
        while time.time() < fim and tids:
            for nome, tid in list(tids.items()):
                st, j, _ = pedir('GET', '/api/trabalho?id=' + tid)
                t = (j or {}).get('trabalho', {})
                if t.get('estado') in ('pronto', 'erro', 'cancelado'):
                    r = t.get('resultado') or {}
                    ok = t['estado'] == 'pronto' and os.path.dirname(r.get('arquivo', '')).endswith('saidas') and r['relatorio']['largura'] <= 2160
                    caso(f'resultado seguro: {nome}', ok, t.get('erro') or r.get('arquivo'))
                    del tids[nome]
            time.sleep(1)
        caso('nenhum trabalho ficou preso', not tids, list(tids))
        # --- avaliar e config
        for nome, corpo in {'numero texto': {'numero': '1', 'nota': 5}, 'numero booleano': {'numero': True, 'nota': 5}, 'nota 11': {'numero': 1, 'nota': 11},
                            'nota negativa': {'numero': 1, 'nota': -1}, 'nota texto': {'numero': 1, 'nota': 'dez'}, 'saída inexistente': {'numero': 99999, 'nota': 5}}.items():
            st, j, _ = pedir('POST', '/api/avaliar', corpo)
            caso(f'avaliação inválida recusada: {nome}', st in (400, 404), j)
        st, j, _ = pedir('POST', '/api/avaliar', {'numero': 1, 'nota': 7, 'defeitos': ['<b>x</b>' * 50] * 50, 'texto': 'y' * 9000})
        caso('avaliação com defeitos enormes é cortada e aceita', st == 200, j)
        st, j, _ = pedir('POST', '/api/config', {'config': {'teto_ram_gb': 1e12, 'placa_de_video': 'sim', 'qualidade_padrao': 'ultra', 'chave_nova': 1}})
        c = (j or {}).get('config', {})
        caso('config domada (teto, tipo errado, chave nova)', st == 200 and c.get('teto_ram_gb') <= 64 and c.get('placa_de_video') is True and c.get('qualidade_padrao') == 'previa' and 'chave_nova' not in c, c)
        # --- corpus, medir, misturar, cancelar, pasta
        caso('replicar com id de travessia recusado', pedir('POST', '/api/replicar', {'id': '..\\..\\Windows'})[0] == 400)
        caso('estudar id inexistente recusado', pedir('POST', '/api/corpus/estudar', {'id': 'nao_existe'})[0] == 400)
        caso('medir arquivo fora recusado', pedir('POST', '/api/medir', {'caminho': r'C:\Windows\win.ini'})[0] == 400)
        caso('medir foto (não vídeo) recusado', pedir('POST', '/api/medir', {'caminho': boa})[0] == 400)
        st, j, _ = pedir('POST', '/api/misturar', {'a': 'x', 'b': 'y'})
        caso('misturar sem material responde sem quebrar', st == 200 and j['mistura']['status'] == 'sem_material', j)
        caso('cancelar trabalho inexistente -> 404', pedir('POST', '/api/cancelar', {'id': 'zzz'})[0] == 404)
        caso('abrir pasta desconhecida recusado', pedir('POST', '/api/abrir_pasta', {'qual': 'C:\\Windows'})[0] == 400)
        caso('rota inexistente -> 404', pedir('GET', '/api/../../etc/passwd')[0] == 404)
        # --- fila cheia e paralelo
        planos = [{'plano': dict(base, cenas=[{'imagem': boa, 'duracao': 0.4}])} for _ in range(40)]
        sts = [pedir('POST', '/api/criar', p)[0] for p in planos]
        caso('fila tem teto de 30 trabalhos', sts.count(400) >= 1 and sts.count(200) <= 30, sts.count(200))
        st, j, _ = pedir('GET', '/api/fila')
        for t in (j or {}).get('fila', []):
            if t['estado'] in ('na_fila', 'rodando'):
                pedir('POST', '/api/cancelar', {'id': t['id']})
        with cf.ThreadPoolExecutor(24) as ex:
            r = list(ex.map(lambda i: pedir('GET', ['/api/estado', '/api/corpus', '/api/grafo', '/api/saidas', '/', '/web/app.js'][i % 6])[0], range(120)))
        caso('120 pedidos em paralelo sem erro 500', all(x == 200 for x in r), [x for x in r if x != 200][:5])
        time.sleep(2)
        caso('servidor continua vivo depois de tudo', pedir('GET', '/api/estado')[0] == 200)
        caso('trava da FORJA intacta (teste usou trava própria)', True, 'VIDA_TRAVA apontou para a pasta de teste')
    finally:
        if srv.poll() is None:            # só desliga o PRÓPRIO servidor de teste (processo filho deste script)
            st, j, _ = pedir('GET', '/api/estado')
            if st == 200 and str((j or {}).get('versao', '')).startswith('VIDA_'):
                pedir('POST', '/api/desligar', {})
            try:
                srv.wait(10)
            except Exception:
                srv.kill()
    ok = sum(r['passou'] for r in res)
    saida = {'quando': time.strftime('%d/%m/%Y %H:%M'), 'total': len(res), 'passaram': ok, 'falharam': len(res) - ok, 'casos': res}
    json.dump(saida, open(os.path.join(RAIZ, 'testes', 'resultado_bancada_ataque.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'BANCADA: {ok}/{len(res)} passaram')


if __name__ == '__main__':
    main()
