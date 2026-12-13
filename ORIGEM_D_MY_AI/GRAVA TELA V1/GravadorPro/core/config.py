# -*- coding: utf-8 -*-
"""
config.py - Estado/configuracao central do GravadorPro.
Tudo que os modulos precisam compartilhar mora aqui.
"""
import os
import json

PASTA_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_SAIDA = os.path.join(PASTA_BASE, "gravacoes")
PASTA_TEMP = os.path.join(PASTA_BASE, "_temp")
ARQ_CONFIG = os.path.join(PASTA_BASE, "config.json")

os.makedirs(PASTA_SAIDA, exist_ok=True)
os.makedirs(PASTA_TEMP, exist_ok=True)

# valores padrao
PADRAO = {
    "fps": 20,
    "qualidade": 80,          # 1-100 (usado no remoto p/ jpeg)
    "monitor": 1,             # 1 = monitor principal (mss)
    "regiao": None,           # {left, top, width, height} ou None = tela toda
    "webcam_ativa": False,
    "webcam_indice": 0,
    "webcam_pos": "inferior_direito",  # canto do overlay
    "webcam_escala": 0.20,    # % da largura da tela
    "audio_ativo": True,
    "audio_dispositivo": None,  # None = padrao do SO
    "mostrar_cursor": True,
    "atalhos": {
        "iniciar_parar": "f9",
        "pausar": "f10",
        "regiao": "f4",
        "webcam": "f8",
    },
    # remoto
    "remoto_porta": 50007,
    "remoto_senha": "muda_essa_senha",
}


def carregar():
    cfg = dict(PADRAO)
    if os.path.exists(ARQ_CONFIG):
        try:
            with open(ARQ_CONFIG, "r", encoding="utf-8") as f:
                salvo = json.load(f)
            cfg.update(salvo)
            # garante que sub-dict de atalhos fique completo
            atalhos = dict(PADRAO["atalhos"])
            atalhos.update(cfg.get("atalhos", {}))
            cfg["atalhos"] = atalhos
        except Exception as e:
            print("[config] erro ao ler config.json, usando padrao:", e)
    return cfg


def salvar(cfg):
    try:
        with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print("[config] erro ao salvar:", e)
