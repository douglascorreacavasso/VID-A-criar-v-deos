# -*- coding: utf-8 -*-
"""Receptor do feed (Claude, 16/11/2026, infraestrutura). Escuta só em 127.0.0.1:8791.
Recebe a ficha de um vídeo público do PixVerse que a página já carregou, tira os dados pessoais do autor
(conta, e-mail, telefone, avatar) e grava em E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE\fichas.jsonl.
Nada de cookie nem senha passa por aqui. Fecha sozinho depois de 40 min parado."""
import json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
DEST = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE'
ARQ = os.path.join(DEST, 'fichas.jsonl')
PESSOAIS = {'account_info', 'account_id', 'avatar', 'nick_name', 'Mail', 'Email', 'PhoneNum', 'gmail', 'DiscordUserId', 'Username', 'Nickname'}
ultimo = [time.time()]
vistos = set()
if os.path.exists(ARQ):
    for l in open(ARQ, encoding='utf-8'):
        try: vistos.add(str(json.loads(l)['feed_id']))
        except Exception: pass

def limpar(r):
    if isinstance(r, dict):
        return {k: limpar(v) for k, v in r.items() if k not in PESSOAIS}
    if isinstance(r, list):
        return [limpar(x) for x in r]
    return r

class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', 'https://app.pixverse.ai')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Private-Network', 'true')
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()
    def do_POST(self):
        ultimo[0] = time.time()
        n = int(self.headers.get('Content-Length', 0) or 0)
        if n <= 0 or n > 3_000_000:
            self.send_response(413); self._cors(); self.end_headers(); return
        try:
            dados = json.loads(self.rfile.read(n).decode('utf-8'))
            itens = dados if isinstance(dados, list) else [dados]
            novos = 0
            with open(ARQ, 'a', encoding='utf-8') as f:
                for it in itens:
                    r = it.get('Resp', it) if isinstance(it, dict) else None
                    if not isinstance(r, dict) or 'feed_id' not in r: continue
                    fid = str(r['feed_id'])
                    if fid in vistos: continue
                    vistos.add(fid); novos += 1
                    f.write(json.dumps(limpar(r), ensure_ascii=False) + '\n')
            corpo = json.dumps({'ok': True, 'novos': novos, 'total': len(vistos)}).encode()
            self.send_response(200)
        except Exception as e:
            corpo = json.dumps({'ok': False, 'erro': str(e)[:200]}).encode(); self.send_response(400)
        self._cors(); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(corpo)
    def log_message(self, *a): pass

def vigia(srv):
    while True:
        time.sleep(30)
        if time.time() - ultimo[0] > 2400:
            srv.shutdown(); return

if __name__ == '__main__':
    os.makedirs(DEST, exist_ok=True)
    srv = ThreadingHTTPServer(('127.0.0.1', 8791), H)
    threading.Thread(target=vigia, args=(srv,), daemon=True).start()
    print('receptor no ar 127.0.0.1:8791 ->', ARQ, flush=True)
    srv.serve_forever()
