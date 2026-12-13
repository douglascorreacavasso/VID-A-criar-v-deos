# -*- coding: utf-8 -*-
"""
atalhos.py - Registra atalhos globais (funcionam mesmo com a janela minimizada).
Usa a lib 'keyboard'. Em alguns Windows precisa rodar como admin.
"""
try:
    import keyboard
except ImportError:
    keyboard = None


class GerenciadorAtalhos:
    def __init__(self):
        self._registrados = []
        self.ativo = keyboard is not None

    def registrar(self, mapa):
        """mapa = { 'f9': funcao, 'f10': funcao, ... }"""
        if keyboard is None:
            print("[atalhos] lib 'keyboard' ausente -> atalhos globais desligados.")
            return
        self.limpar()
        for tecla, fn in mapa.items():
            if not tecla:
                continue
            try:
                h = keyboard.add_hotkey(tecla, fn)
                self._registrados.append(h)
            except Exception as e:
                print(f"[atalhos] falha ao registrar {tecla}: {e}")

    def limpar(self):
        if keyboard is None:
            return
        for h in self._registrados:
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                pass
        self._registrados = []
