# -*- coding: utf-8 -*-
"""(22/11) Régua do VID&A: em cada vídeo, de 12 quadros, o CLIP (só como régua) diz se o que foi pedido aparece.
Para cada quadro: entre as frases candidatas, qual é a mais parecida. Acerto = a frase do pedido sai em 1º.
Python com transformers (o do ACE-Step do Orfeu). Uso: python medir_sujeito_clip.py saida.json video1.mp4="frase certa" ...
As frases candidatas são todas as frases certas da lista + distratores.
"""
import json
import sys

import cv2
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

CLIP = r"E:\MODELOS_AI\clip-vit-large-patch14"
DISTRATORES = ["a photo of an empty grass field with sky", "a photo of an empty beach", "a photo of colored abstract pulses",
               "a photo of a woman", "a photo of a man", "a photo of a car"]


def main():
    saida = sys.argv[1]
    pares = [a.split("=", 1) for a in sys.argv[2:]]
    frases = [f for _, f in pares] + DISTRATORES
    disp = "cuda" if torch.cuda.is_available() else "cpu"
    mod = CLIPModel.from_pretrained(CLIP, local_files_only=True).to(disp).eval()
    proc = CLIPProcessor.from_pretrained(CLIP, local_files_only=True)
    with torch.no_grad():
        T = mod.get_text_features(**proc(text=frases, return_tensors="pt", padding=True).to(disp))
        T = T / T.norm(dim=-1, keepdim=True)
    res = {}
    for video, certa in pares:
        cap = cv2.VideoCapture(video)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        acertos, linhas = 0, []
        for k in range(12):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((k + 0.5) * n / 12))
            ok, q = cap.read()
            if not ok:
                continue
            with torch.no_grad():
                I = mod.get_image_features(**proc(images=Image.fromarray(cv2.cvtColor(q, cv2.COLOR_BGR2RGB)), return_tensors="pt").to(disp))
                I = I / I.norm(dim=-1, keepdim=True)
                s = (I @ T.T)[0]
            top = frases[int(torch.argmax(s))]
            acertos += top == certa
            linhas.append(top)
        res[video] = dict(certa=certa, acerto=round(acertos / max(1, len(linhas)), 3), quadros=len(linhas), o_que_viu=linhas)
        print("%s: %d de %d quadros mostram '%s'" % (video.split("\\")[-1], acertos, len(linhas), certa), flush=True)
    json.dump(res, open(saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
