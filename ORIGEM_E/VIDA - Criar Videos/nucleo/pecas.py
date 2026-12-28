# -*- coding: utf-8 -*-
"""Peças que o VID&A pega emprestadas, sem reescrever (Claude, 16/11/2026, infraestrutura).

- Criatividade do Nerael, SEPARADA do cérebro: `programas4.py` da Mesa Criativa (P16 novidade e espécies, P22 construtor por
  restrições, P23 mistura conceitual). Lida direto da FORJA; nunca toca no .ngb. Tudo o que sai dela é "hipótese".
- Detectores de padrão do MCR-META V3 (dados massivos): período, tendência e mudança de regime em séries (aqui, séries por quadro).
- Contrato GEP V1 (`gep.py`): o aprendizado do programa no formato do cérebro.
Se a fonte original sumir ou quebrar, usa a cópia de reserva em `nucleo/copia_pecas` (mesmo código, sha anotado em ORIGEM).
"""
import hashlib
import importlib.util
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RESERVA = os.path.join(AQUI, 'copia_pecas')
FORJA = r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA'
CRIATIVA = os.path.join(FORJA, 'MAPA_RECONEXAO', 'MESA_OCIOSA', 'GITHUB_V1')
GEP_DIR = os.path.join(FORJA, 'CONTRATO_GRAFO_PROGRAMAS')
MCR_DIR = r'C:\Users\Douglas\Downloads\EXTRA      NOVOS ITENS PARA NERAEL\MCR_META_V3\MCR_META_V3_FUNCIONAL'
ORIGEM = {}


def _sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def _modulo(nome, pastas):
    for pasta in pastas:
        arq = os.path.join(pasta, nome + '.py')
        if not os.path.isfile(arq):
            continue
        try:
            spec = importlib.util.spec_from_file_location('vida_' + nome, arq)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            ORIGEM[nome] = {'arquivo': arq, 'sha': _sha(arq), 'reserva': pasta == RESERVA}
            return mod
        except Exception as ex:
            ORIGEM[nome] = {'erro': repr(ex)[:300]}
    return None


ISOLADO = os.environ.get('VIDA_PECAS_ISOLADAS') == '1'
criativa = _modulo('programas4', [RESERVA] if ISOLADO else [CRIATIVA, RESERVA])
gep_mod = _modulo('gep', [RESERVA] if ISOLADO else [GEP_DIR, RESERVA])
GEP = getattr(gep_mod, 'GEP', None)

sinais = None
for _p in ((os.path.join(RESERVA, 'mcr'),) if ISOLADO else (MCR_DIR, os.path.join(RESERVA, 'mcr'))):
    if os.path.isdir(os.path.join(_p, 'mcrmeta')):
        if _p not in sys.path:
            sys.path.insert(0, _p)
        try:
            from mcrmeta import signals as sinais          # noqa: E402
            ORIGEM['mcr_signals'] = {'arquivo': os.path.join(_p, 'mcrmeta', 'signals.py'),
                                     'sha': _sha(os.path.join(_p, 'mcrmeta', 'signals.py')), 'reserva': _p != MCR_DIR}
            break
        except Exception as ex:
            ORIGEM['mcr_signals'] = {'erro': repr(ex)[:300]}
            sinais = None


def estado():
    return {'criatividade': criativa is not None, 'mcr': sinais is not None, 'gep': GEP is not None, 'origem': ORIGEM}
