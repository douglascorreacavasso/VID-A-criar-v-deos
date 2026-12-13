# -*- coding: utf-8 -*-
"""
seletor_regiao.py - Cobre a tela com um overlay translucido e deixa o
usuario arrastar um retangulo. Retorna {left, top, width, height}.
"""
import tkinter as tk


def selecionar_regiao(root=None):
    resultado = {"valor": None}

    janela = tk.Toplevel(root) if root else tk.Tk()
    janela.attributes("-fullscreen", True)
    try:
        janela.attributes("-alpha", 0.30)
    except tk.TclError:
        pass
    janela.attributes("-topmost", True)
    janela.config(cursor="crosshair", bg="black")

    canvas = tk.Canvas(janela, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    canvas.create_text(
        janela.winfo_screenwidth() // 2, 40,
        text="Arraste para selecionar a area  |  ESC cancela",
        fill="white", font=("Segoe UI", 16, "bold"))

    estado = {"x0": 0, "y0": 0, "rect": None}

    def press(e):
        estado["x0"], estado["y0"] = e.x, e.y
        if estado["rect"]:
            canvas.delete(estado["rect"])
        estado["rect"] = canvas.create_rectangle(
            e.x, e.y, e.x, e.y, outline="#00e5ff", width=2)

    def drag(e):
        if estado["rect"]:
            canvas.coords(estado["rect"], estado["x0"], estado["y0"], e.x, e.y)

    def solta(e):
        x0, y0 = estado["x0"], estado["y0"]
        x1, y1 = e.x, e.y
        left, top = min(x0, x1), min(y0, y1)
        w, h = abs(x1 - x0), abs(y1 - y0)
        if w > 10 and h > 10:
            resultado["valor"] = {"left": left, "top": top,
                                  "width": w, "height": h}
        janela.destroy()

    def cancela(e):
        janela.destroy()

    canvas.bind("<ButtonPress-1>", press)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", solta)
    janela.bind("<Escape>", cancela)

    if root:
        janela.grab_set()
        janela.wait_window()
    else:
        janela.mainloop()

    return resultado["valor"]


if __name__ == "__main__":
    print(selecionar_regiao())
