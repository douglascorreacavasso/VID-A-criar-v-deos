# -*- coding: utf-8 -*-
"""
GravadorPro - main.py
Interface principal. Grava tela local (tela toda / regiao), webcam overlay,
audio, tela de maquina remota, com atalhos globais e saida em MP4.
"""
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import config
from core.gravador import Gravador, tem_ffmpeg
from core.seletor_regiao import selecionar_regiao
from core.atalhos import GerenciadorAtalhos
from core.remoto_cliente import ClienteRemoto

# paleta
BG = "#1b1e24"
BG2 = "#23272f"
CARD = "#2a2f3a"
CARD_SEL = "#0e3a44"
ACENTO = "#00e5ff"
REC = "#ff4b4b"
TXT = "#e8e8e8"
TXT2 = "#9aa0aa"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = config.carregar()
        self.title("GravadorPro")
        self.configure(bg=BG)
        self.geometry("1000x560")
        self.minsize(900, 520)

        self.modo = tk.StringVar(value="tela")  # tela | regiao | remoto
        self.gravador = None
        self.cliente_remoto = None
        self.gravando = False

        self._montar_ui()

        # atalhos globais
        self.atalhos = GerenciadorAtalhos()
        self._registrar_atalhos()

        self._tick_timer()
        self.protocol("WM_DELETE_WINDOW", self._sair)

    # ---------------- UI ----------------
    def _montar_ui(self):
        topo = tk.Frame(self, bg=BG2, height=54)
        topo.pack(fill="x")
        tk.Label(topo, text="●", fg=REC, bg=BG2,
                 font=("Segoe UI", 16)).pack(side="left", padx=(16, 4))
        tk.Label(topo, text="GravadorPro", fg=TXT, bg=BG2,
                 font=("Segoe UI", 15, "bold")).pack(side="left")
        tk.Label(topo, text="MP4 • tela • webcam • remoto", fg=TXT2, bg=BG2,
                 font=("Segoe UI", 9)).pack(side="left", padx=10)
        tk.Button(topo, text="⚙ Config", command=self._abrir_config,
                  bg=BG2, fg=TXT, bd=0, activebackground=CARD,
                  font=("Segoe UI", 10)).pack(side="right", padx=12)

        corpo = tk.Frame(self, bg=BG)
        corpo.pack(fill="both", expand=True, padx=16, pady=12)

        # ---- cartoes de modo ----
        cartoes = tk.Frame(corpo, bg=BG)
        cartoes.pack(fill="x")

        self.card_tela = self._cartao(cartoes, "🖥  Tela toda",
                                      "Grava o monitor inteiro", "tela")
        self.card_reg = self._cartao(cartoes, "◱  Personalizar",
                                     "Selecione uma area", "regiao")
        self.card_rem = self._cartao(cartoes, "🌐  Remoto",
                                     "Grava tela de outra maquina", "remoto")
        for c in (self.card_tela, self.card_reg, self.card_rem):
            c.pack(side="left", expand=True, fill="both", padx=6)

        # ---- fontes (webcam / mic / audio) ----
        fontes = tk.Frame(corpo, bg=BG)
        fontes.pack(fill="x", pady=(14, 6))

        self.v_webcam = tk.BooleanVar(value=self.cfg.get("webcam_ativa"))
        self.v_audio = tk.BooleanVar(value=self.cfg.get("audio_ativo"))
        self._toggle(fontes, "📷 Webcam (overlay)", self.v_webcam,
                     self._on_webcam).pack(side="left", padx=6)
        self._toggle(fontes, "🎙 Audio (microfone)", self.v_audio,
                     self._on_audio).pack(side="left", padx=6)

        tk.Label(fontes, text="FPS:", fg=TXT2, bg=BG,
                 font=("Segoe UI", 10)).pack(side="left", padx=(20, 4))
        self.spin_fps = tk.Spinbox(fontes, from_=5, to=60, width=4,
                                   bg=CARD, fg=TXT, buttonbackground=CARD,
                                   command=self._on_fps)
        self.spin_fps.delete(0, "end")
        self.spin_fps.insert(0, str(self.cfg.get("fps", 20)))
        self.spin_fps.pack(side="left")

        if not tem_ffmpeg():
            tk.Label(fontes, text="⚠ ffmpeg nao encontrado: audio nao sera "
                     "juntado ao video (so imagem).", fg="#ffb454", bg=BG,
                     font=("Segoe UI", 9)).pack(side="right", padx=6)

        # ---- painel central: botao REC + timer ----
        centro = tk.Frame(corpo, bg=BG)
        centro.pack(fill="both", expand=True, pady=10)

        self.btn_rec = tk.Button(centro, text="REC", command=self._alternar_gravacao,
                                 bg=REC, fg="white", font=("Segoe UI", 26, "bold"),
                                 width=8, height=2, bd=0, activebackground="#d63a3a",
                                 cursor="hand2")
        self.btn_rec.pack(pady=(10, 6))

        self.lbl_timer = tk.Label(centro, text="00:00:00", fg=TXT, bg=BG,
                                  font=("Consolas", 22, "bold"))
        self.lbl_timer.pack()

        botoes = tk.Frame(centro, bg=BG)
        botoes.pack(pady=6)
        self.btn_pausa = tk.Button(botoes, text="⏸ Pausar (F10)",
                                   command=self._pausar, state="disabled",
                                   bg=CARD, fg=TXT, bd=0, padx=12, pady=6,
                                   activebackground=BG2)
        self.btn_pausa.pack(side="left", padx=6)
        tk.Button(botoes, text="📁 Abrir pasta", command=self._abrir_pasta,
                  bg=CARD, fg=TXT, bd=0, padx=12, pady=6,
                  activebackground=BG2).pack(side="left", padx=6)

        # ---- rodape: atalhos + status ----
        rod = tk.Frame(self, bg=BG2)
        rod.pack(fill="x", side="bottom")
        a = self.cfg["atalhos"]
        atalho_txt = (f"Atalhos:  {a['iniciar_parar'].upper()} Iniciar/Parar   "
                      f"{a['pausar'].upper()} Pausar   "
                      f"{a['regiao'].upper()} Regiao   "
                      f"{a['webcam'].upper()} Webcam")
        tk.Label(rod, text=atalho_txt, fg=TXT2, bg=BG2,
                 font=("Segoe UI", 9)).pack(side="left", padx=12, pady=6)
        self.lbl_status = tk.Label(rod, text="Pronto.", fg=ACENTO, bg=BG2,
                                   font=("Segoe UI", 9))
        self.lbl_status.pack(side="right", padx=12)

        self._atualizar_cartoes()

    def _cartao(self, pai, titulo, sub, valor):
        f = tk.Frame(pai, bg=CARD, cursor="hand2", height=110)
        f.pack_propagate(False)
        lbl = tk.Label(f, text=titulo, fg=TXT, bg=CARD, font=("Segoe UI", 13, "bold"))
        lbl.pack(pady=(18, 2))
        sublbl = tk.Label(f, text=sub, fg=TXT2, bg=CARD, font=("Segoe UI", 9))
        sublbl.pack()
        for w in (f, lbl, sublbl):
            w.bind("<Button-1>", lambda e, v=valor: self._selecionar_modo(v))
        f._widgets = (lbl, sublbl)
        return f

    def _toggle(self, pai, texto, var, cmd):
        return tk.Checkbutton(pai, text=texto, variable=var, command=cmd,
                              bg=BG, fg=TXT, selectcolor=BG2,
                              activebackground=BG, activeforeground=ACENTO,
                              font=("Segoe UI", 10), bd=0,
                              highlightthickness=0)

    def _atualizar_cartoes(self):
        for card, valor in ((self.card_tela, "tela"),
                            (self.card_reg, "regiao"),
                            (self.card_rem, "remoto")):
            sel = self.modo.get() == valor
            cor = CARD_SEL if sel else CARD
            card.config(bg=cor, highlightbackground=ACENTO if sel else CARD,
                        highlightthickness=2 if sel else 0)
            for w in card._widgets:
                w.config(bg=cor)

    # ---------------- acoes ----------------
    def _selecionar_modo(self, valor):
        if self.gravando:
            return
        self.modo.set(valor)
        if valor == "regiao":
            self._escolher_regiao()
        self._atualizar_cartoes()

    def _escolher_regiao(self):
        self.withdraw()
        self.update()
        reg = selecionar_regiao(self)
        self.deiconify()
        if reg:
            self.cfg["regiao"] = reg
            self._status(f"Regiao: {reg['width']}x{reg['height']}")
        else:
            self._status("Selecao de regiao cancelada.")

    def _on_webcam(self):
        self.cfg["webcam_ativa"] = self.v_webcam.get()

    def _on_audio(self):
        self.cfg["audio_ativo"] = self.v_audio.get()

    def _on_fps(self):
        try:
            self.cfg["fps"] = int(self.spin_fps.get())
        except ValueError:
            pass

    def _alternar_gravacao(self):
        if self.gravando:
            self._parar()
        else:
            self._iniciar()

    def _iniciar(self):
        self._on_fps()
        modo = self.modo.get()

        if modo == "remoto":
            self._iniciar_remoto()
            return

        # local (tela ou regiao)
        self.cfg["regiao"] = self.cfg.get("regiao") if modo == "regiao" else None
        if modo == "regiao" and not self.cfg.get("regiao"):
            messagebox.showwarning("Regiao", "Selecione uma regiao primeiro (card Personalizar).")
            return

        self.gravador = Gravador(self.cfg, config.PASTA_TEMP, config.PASTA_SAIDA,
                                 on_status=self._status_thread)
        self.gravador.iniciar()
        self._modo_gravando(True)

    def _iniciar_remoto(self):
        host = simpledialog.askstring("Remoto", "IP da maquina remota:",
                                      parent=self)
        if not host:
            return
        self.cliente_remoto = ClienteRemoto(
            host, self.cfg["remoto_porta"], self.cfg["remoto_senha"],
            config.PASTA_SAIDA, fps=self.cfg.get("fps", 15),
            on_status=self._status_thread)
        self.cliente_remoto.iniciar()
        self._modo_gravando(True)

    def _parar(self):
        def trabalho():
            if self.gravador:
                self.gravador.parar()
                self.gravador = None
            if self.cliente_remoto:
                self.cliente_remoto.parar()
                self.cliente_remoto = None
            self.after(0, lambda: self._modo_gravando(False))
        threading.Thread(target=trabalho, daemon=True).start()
        self._status("Finalizando...")

    def _pausar(self):
        if self.gravador:
            self.gravador.pausar()

    def _modo_gravando(self, ligado):
        self.gravando = ligado
        if ligado:
            self.btn_rec.config(text="STOP", bg="#444")
            self.btn_pausa.config(state="normal")
        else:
            self.btn_rec.config(text="REC", bg=REC)
            self.btn_pausa.config(state="disabled")
            self.lbl_timer.config(text="00:00:00")
        self._atualizar_cartoes()

    # ---------------- atalhos ----------------
    def _registrar_atalhos(self):
        a = self.cfg["atalhos"]
        self.atalhos.registrar({
            a["iniciar_parar"]: lambda: self.after(0, self._alternar_gravacao),
            a["pausar"]: lambda: self.after(0, self._pausar),
            a["regiao"]: lambda: self.after(0, lambda: self._selecionar_modo("regiao")),
            a["webcam"]: lambda: self.after(0, self._toggle_webcam_atalho),
        })
        if not self.atalhos.ativo:
            self._status("Atalhos globais off (instale 'keyboard' e rode como admin).")

    def _toggle_webcam_atalho(self):
        self.v_webcam.set(not self.v_webcam.get())
        self._on_webcam()

    # ---------------- diversos ----------------
    def _abrir_pasta(self):
        p = config.PASTA_SAIDA
        try:
            if sys.platform.startswith("win"):
                os.startfile(p)
            elif sys.platform == "darwin":
                os.system(f'open "{p}"')
            else:
                os.system(f'xdg-open "{p}"')
        except Exception:
            messagebox.showinfo("Pasta", p)

    def _abrir_config(self):
        JanelaConfig(self, self.cfg)

    def _status(self, msg):
        self.lbl_status.config(text=msg)

    def _status_thread(self, msg):
        self.after(0, lambda: self._status(msg))

    def _tick_timer(self):
        if self.gravando and self.gravador:
            seg = int(self.gravador.tempo_decorrido())
            h, r = divmod(seg, 3600)
            m, s = divmod(r, 60)
            self.lbl_timer.config(text=f"{h:02d}:{m:02d}:{s:02d}")
        self.after(500, self._tick_timer)

    def _sair(self):
        if self.gravando:
            if not messagebox.askyesno("Sair", "Gravacao em andamento. Sair mesmo?"):
                return
            try:
                if self.gravador:
                    self.gravador.parar()
                if self.cliente_remoto:
                    self.cliente_remoto.parar()
            except Exception:
                pass
        self.atalhos.limpar()
        config.salvar(self.cfg)
        self.destroy()


class JanelaConfig(tk.Toplevel):
    def __init__(self, pai, cfg):
        super().__init__(pai)
        self.cfg = cfg
        self.title("Configuracoes")
        self.configure(bg=BG)
        self.geometry("420x360")
        self.resizable(False, False)

        tk.Label(self, text="Configuracoes", fg=TXT, bg=BG,
                 font=("Segoe UI", 14, "bold")).pack(pady=10)

        self._campo("Porta remota:", "remoto_porta")
        self._campo("Senha remota:", "remoto_senha")
        self._campo("Indice webcam (0,1,..):", "webcam_indice")
        self._campo("Qualidade remoto (1-100):", "qualidade")

        tk.Label(self, text="Posicao da webcam:", fg=TXT2, bg=BG).pack(anchor="w", padx=20)
        self.pos = tk.StringVar(value=cfg.get("webcam_pos"))
        ttk.Combobox(self, textvariable=self.pos, values=[
            "inferior_direito", "inferior_esquerdo",
            "superior_direito", "superior_esquerdo"]).pack(padx=20, fill="x")

        tk.Button(self, text="Salvar", command=self._salvar, bg=ACENTO,
                  fg="#00323a", font=("Segoe UI", 11, "bold"), bd=0,
                  padx=20, pady=6).pack(pady=16)

    def _campo(self, rotulo, chave):
        tk.Label(self, text=rotulo, fg=TXT2, bg=BG).pack(anchor="w", padx=20)
        e = tk.Entry(self, bg=CARD, fg=TXT, insertbackground=TXT)
        e.insert(0, str(self.cfg.get(chave, "")))
        e.pack(padx=20, fill="x", pady=(0, 6))
        setattr(self, f"_e_{chave}", e)

    def _salvar(self):
        try:
            self.cfg["remoto_porta"] = int(self._e_remoto_porta.get())
            self.cfg["remoto_senha"] = self._e_remoto_senha.get()
            self.cfg["webcam_indice"] = int(self._e_webcam_indice.get())
            self.cfg["qualidade"] = int(self._e_qualidade.get())
            self.cfg["webcam_pos"] = self.pos.get()
            config.salvar(self.cfg)
            messagebox.showinfo("OK", "Configuracoes salvas.")
            self.destroy()
        except ValueError:
            messagebox.showerror("Erro", "Confira os valores numericos.")


if __name__ == "__main__":
    App().mainloop()
