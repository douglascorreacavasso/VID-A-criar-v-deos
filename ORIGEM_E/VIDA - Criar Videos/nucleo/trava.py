# -*- coding: utf-8 -*-
"""Vaga de processo pesado (FORJA\\TRAVA_PROCESSO_PESADO.json) — Claude, 16/11/2026, infraestrutura.
Mesma regra do executor: a trava é abandonada se o pid dela não existe mais, se foi pega antes do PC ligar,
ou se não tem pid e não é renovada há mais de 3 h. O VID&A grava o próprio pid e solta ao terminar."""
import datetime as dt
import json
import os
import time

import psutil

TRAVA = os.environ.get('VIDA_TRAVA', r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\TRAVA_PROCESSO_PESADO.json')
DONO = 'VID&A (programa de criar vídeos)'
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs', 'travas.jsonl')


def ler():
    try:
        with open(TRAVA, encoding='utf-8') as f:
            return json.load(f), os.path.getmtime(TRAVA)
    except FileNotFoundError:
        return None, None
    except Exception:
        try:
            return {'dono': '(trava ilegível)'}, os.path.getmtime(TRAVA)
        except OSError:
            return None, None


def abandonada(t, mtime):
    pid = t.get('pid')
    if isinstance(pid, int) and pid > 0 and not psutil.pid_exists(pid):
        return f'o processo {pid} que pegou a trava não existe mais'
    try:
        desde = dt.datetime.fromisoformat(t['desde']).timestamp()
    except Exception:
        desde = mtime or time.time()
    if desde < psutil.boot_time():
        return 'foi pega antes do PC ligar de novo'
    sem_pid = not (isinstance(pid, int) and pid > 0)
    if sem_pid and time.time() - max(desde, mtime or 0) > 3 * 3600:
        return f'pega por "{t.get("dono")}" sem número de processo e sem renovar há mais de 3 h'
    return None


def situacao():
    t, m = ler()
    if not t:
        return {'livre': True}
    if t.get('dono') == DONO and t.get('pid') == os.getpid():
        return {'livre': True, 'minha': True}
    motivo = abandonada(t, m)
    return {'livre': bool(motivo), 'dono': t.get('dono'), 'o_que': t.get('o_que'), 'desde': t.get('desde'), 'abandonada': motivo}


def pegar(o_que):
    s = situacao()
    if not s['livre']:
        return False, s
    if s.get('abandonada'):
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'quando': dt.datetime.now().isoformat(), 'peguei_trava_abandonada': s}, ensure_ascii=False) + '\n')
    dados = {'dono': DONO, 'desde': dt.datetime.now(dt.timezone.utc).isoformat(), 'o_que': o_que[:120], 'pid': os.getpid()}
    tmp = TRAVA + '.vida.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False)
    os.replace(tmp, TRAVA)
    return True, dados


def soltar():
    t, _ = ler()
    if t and t.get('dono') == DONO and t.get('pid') == os.getpid():
        try:
            os.remove(TRAVA)
        except OSError:
            pass
