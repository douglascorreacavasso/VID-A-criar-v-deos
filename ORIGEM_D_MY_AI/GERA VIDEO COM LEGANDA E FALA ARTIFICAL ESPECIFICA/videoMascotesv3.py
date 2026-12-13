# -*- coding: utf-8 -*-
"""
videoMascotes_hibrido.py
Script híbrido, dinâmico e resiliente para gerar vídeo de até 10s
com narração (gTTS -> fallback pyttsx3 -> fallback sem voz),
legendas com PIL (sem ImageMagick), efeitos e música de fundo.

Compatível com Windows/conda. Evita ANTIALIAS descontinuado do Pillow.
"""

import os, sys, glob, subprocess, math, tempfile
from pathlib import Path

# =========================
# 1) PATCH PIL (Pillow >=10)
# =========================
try:
    from PIL import Image, ImageDraw, ImageFont
    if not hasattr(Image, 'ANTIALIAS'):
        # Compat para MoviePy antigo e nossos redimensionamentos com PIL
        Image.ANTIALIAS = Image.Resampling.LANCZOS
except Exception:
    pass  # vai tentar instalar pillow mais adiante se faltar

# =========================
# 2) GARANTIR DEPENDÊNCIAS
# =========================
def ensure_pkg(pkg, version=None):
    """Instala pacote via pip se necessário. Retorna True/False."""
    try:
        __import__(pkg)
        return True
    except ImportError:
        try:
            if version:
                subprocess.check_call([sys.executable, "-m", "pip", "install", f"{pkg}=={version}"])
            else:
                subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])
            __import__(pkg)
            return True
        except Exception:
            return False

# pillow para PIL/Fonts
ensure_pkg("PIL")
# moviepy: tenta versão estável 1.0.3 se a 2.x der problema
if not ensure_pkg("moviepy"):
    ensure_pkg("moviepy", "1.0.3")

# gTTS online
ensure_pkg("gTTS")
# pyttsx3 offline como fallback (no Windows pode precisar pypiwin32)
if not ensure_pkg("pyttsx3"):
    ensure_pkg("pyttsx3")
    ensure_pkg("pypiwin32")  # ajuda no Windows

# Agora podemos importar com segurança
from moviepy.editor import (
    ImageClip, AudioFileClip, CompositeAudioClip, concatenate_audioclips,
    concatenate_videoclips, CompositeVideoClip, vfx, AudioClip
)
from gtts import gTTS

# =========================
# 3) CONFIGURAÇÕES DO PROJETO
# =========================
# Você pode fixar um caminho específico aqui; se não existir, detectamos automaticamente.
IMG_PATH = "mascotes.png"        # Se não existir, o script procura .png/.jpg na pasta
MUSIC_PATH = "musica.mp3"        # Opcional. Se não houver, criamos música sintética
OUTPUT_PATH = "video_mascotes.mp4"
V_RES = 720                      # Altura do vídeo
MAX_DURATION = 10.0              # WhatsApp-friendly

# Textos (divididos entre a menina roxa e os meninos)
TEXTO_MENINA  = "Contamos com você para avaliar o nosso atendimento,"
TEXTO_MENINOS = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# =========================
# 4) UTILITÁRIOS
# =========================
def find_image_fallback(img_hint: str) -> str:
    """Se IMG_PATH não existir, tenta achar o primeiro .png/.jpg na pasta."""
    p = Path(img_hint)
    if p.exists():
        return str(p)
    for pat in ("*.png", "*.jpg", "*.jpeg"):
        files = sorted(glob.glob(pat))
        if files:
            return files[0]
    raise FileNotFoundError("Nenhuma imagem encontrada. Coloque um .png/.jpg na pasta.")

def safe_font_paths():
    """Retorna uma lista de fontes prováveis no Windows; cai em DejaVu se disponível."""
    candidates = [
        "arialbd.ttf", "arial.ttf", "ARIALBD.TTF", "ARIAL.TTF",
        str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arialbd.ttf"),
        str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    return [c for c in candidates if Path(c).exists()]

def pil_text_clip(text, duration, video_w=1280, video_h=720,
                  fontsize=48, color=(255,255,255), stroke_color=(0,0,0),
                  stroke_width=2, margin=24):
    """
    Renderiza legenda com PIL em um ImageClip (sem ImageMagick).
    Centraliza horizontalmente e coloca na base com margem.
    """
    # Escolher fonte disponível
    font = None
    for fp in safe_font_paths():
        try:
            font = ImageFont.truetype(fp, fontsize)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()

    # Quebra de linha simples para caber
    # estimativa: largura de caractere ~0.6*fontsize
    max_chars = max(8, int((video_w - 2*margin) / (fontsize * 0.6)))
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if len(test) <= max_chars:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    # Desenhar caixa do texto
    # altura aprox por linha: fontsize*1.3
    line_h = int(fontsize * 1.3)
    txt_h = line_h * len(lines)
    img = Image.new("RGBA", (video_w, txt_h + margin*2), (0,0,0,0))
    draw = ImageDraw.Draw(img)

    # Desenhar com "stroke" manual
    for i, line in enumerate(lines):
        w, h = draw.textsize(line, font=font)
        x = (video_w - w) // 2
        y = margin + i * line_h
        if stroke_width > 0:
            for dx in range(-stroke_width, stroke_width+1):
                for dy in range(-stroke_width, stroke_width+1):
                    if dx*dx + dy*dy == 0:
                        continue
                    draw.text((x+dx, y+dy), line, font=font, fill=stroke_color)
        draw.text((x, y), line, font=font, fill=color)

    # Compor no rodapé do vídeo
    # cria uma faixa transparente do tamanho do quadro e cola a legenda na base
    frame = Image.new("RGBA", (video_w, video_h), (0,0,0,0))
    frame.paste(img, (0, video_h - img.size[1] - margin), img)
    np_frame = __import__("numpy").array(frame.convert("RGB"))

    clip = ImageClip(np_frame).set_duration(duration)
    return clip

def generate_tts(text, outfile, gender_hint="feminino") -> bool:
    """
    Gera TTS em outfile (mp3 ou wav).
    Tenta: gTTS (online) -> pyttsx3 (offline) -> falso (sem voz).
    Retorna True se conseguiu gerar.
    """
    # 1) gTTS
    try:
        tts = gTTS(text, lang='pt', tld='com.br')
        tts.save(outfile)
        return True
    except Exception as e:
        print(f"[TTS] gTTS falhou ({e}). Tentando pyttsx3 offline...")

    # 2) pyttsx3
    try:
        import pyttsx3
        engine = pyttsx3.init()
        # Ajustes de voz/velocidade/volume
        rate = engine.getProperty('rate')
        # vozes infantis: simulação reduzindo rate e subindo pitch é limitada;
        # no Windows, dá p/ escolher vozes diferentes
        engine.setProperty('rate', int(rate*0.9 if gender_hint=='feminino' else rate*1.0))
        engine.setProperty('volume', 1.0)

        # Tentar escolher voz feminina/masculina
        try:
            voices = engine.getProperty('voices')
            chosen = None
            for v in voices:
                name_lower = (v.name or "").lower()
                if gender_hint == "feminino" and ("female" in name_lower or "fem" in name_lower or "pt-br" in name_lower):
                    chosen = v.id; break
                if gender_hint == "masculino" and ("male" in name_lower or "masc" in name_lower or "pt-br" in name_lower):
                    chosen = v.id; break
            if chosen:
                engine.setProperty('voice', chosen)
        except Exception:
            pass

        # pyttsx3 salva WAV melhor que MP3 – ajusta extensão se preciso
        wav_out = Path(outfile).with_suffix(".wav")
        engine.save_to_file(text, str(wav_out))
        engine.runAndWait()
        if wav_out.exists():
            # converter para mp3 se preferir, mas MoviePy lê wav tranquilamente
            Path(outfile).unlink(missing_ok=True)
            Path(wav_out).replace(outfile)
            return True
    except Exception as e:
        print(f"[TTS] pyttsx3 também falhou ({e}). Seguindo sem voz.")

    return False

def synthetic_music(duration: float) -> AudioClip:
    """
    Música sintética simples (sine/beat) para fundo, caso MUSIC_PATH não exista.
    """
    import numpy as np
    base_freqs = [220.0, 262.0, 294.0, 330.0]  # A3, C4, D4, E4
    tempo = 120.0  # BPM
    beat_sec = 60.0/tempo

    def make_frame(t):
        # onda principal com notas trocando a cada 0.5s
        idx = int((t // 0.5) % len(base_freqs))
        f = base_freqs[idx]
        # duas camadas
        s1 = 0.3 * math.sin(2*math.pi*f*t)
        s2 = 0.2 * math.sin(2*math.pi*(f*2)*t)
        # um "kick" simples por batida
        phase = (t % beat_sec) / beat_sec
        kick = 0.1 * math.exp(-10*phase) * math.sin(2*math.pi*60*t)
        return s1 + s2 + kick

    return AudioClip(make_frame, duration=duration, fps=44100)

def clamp_duration(clip, max_d=10.0):
    """Garante que o clipe não passe de max_d segundos."""
    d = clip.duration or max_d
    return clip.subclip(0, min(d, max_d))

# =========================
# 5) PIPELINE
# =========================
def main():
    print("[1/6] Checando imagem...")
    try:
        img_path = find_image_fallback(IMG_PATH)
    except Exception as e:
        print("ERRO:", e)
        print("-> Coloque um arquivo .png/.jpg na pasta (ex: 'mascotes.png').")
        sys.exit(1)

    print("[2/6] Gerando TTS (duas falas)...")
    # Saídas temporárias (mp3 ou wav)
    out_menina = "voz_menina.mp3"
    out_meninos = "voz_meninos.mp3"

    ok_menina = generate_tts(TEXTO_MENINA, out_menina, "feminino")
    ok_meninos = generate_tts(TEXTO_MENINOS, out_meninos, "masculino")

    # Carregar (se existirem) para medir durações; se não, sem voz.
    audio_menina = AudioFileClip(out_menina) if ok_menina else None
    audio_meninos = AudioFileClip(out_meninos) if ok_meninos else None

    if audio_menina and audio_meninos:
        narracao = concatenate_audioclips([audio_menina, audio_meninos])
    elif audio_menina:
        narracao = audio_menina
    elif audio_meninos:
        narracao = audio_meninos
    else:
        narracao = None

    print("[3/6] Preparando clipes de imagem e efeitos...")
    base = ImageClip(img_path).resize(height=V_RES)

    # Durações de cada trecho (se não houver voz, usamos total = 6s)
    dur_menina = audio_menina.duration if audio_menina else 3.0
    dur_meninos = audio_meninos.duration if audio_meninos else 3.0

    # Efeito 1: fala da menina (zoom suave + leve balanço vertical)
    def scale_menina(t):
        return 1.02 + 0.01*math.sin(2*math.pi*t/1.2)
    clip_menina = base.set_duration(dur_menina).resize(scale_menina)

    # Efeito 2: fala dos meninos (balanço horizontal + zoom leve)
    def scale_meninos(t):
        return 1.01 + 0.012*math.sin(2*math.pi*t/0.9)
    def pos_meninos(t):
        dx = 10*math.sin(2*math.pi*t/0.6)   # oscila ~10px
        return ("center", ("center", dx))   # MoviePy aceita tuplas; aqui central + deslocamento
    # Nem todas as versões aceitam nested tuple; se der erro, usaremos center e ignoramos dx
    try:
        clip_meninos = base.set_duration(dur_meninos).resize(scale_meninos).set_position(pos_meninos)
    except Exception:
        clip_meninos = base.set_duration(dur_meninos).resize(scale_meninos)

    # Injetar áudio em cada parte (se existir)
    if audio_menina:
        clip_menina = clip_menina.set_audio(audio_menina)
    if audio_meninos:
        clip_meninos = clip_meninos.set_audio(audio_meninos)

    video_core = concatenate_videoclips([clip_menina, clip_meninos])

    print("[4/6] Gerando legendas (PIL, sem ImageMagick)...")
    # Legendas sincronizadas com cada fala
    w, h = video_core.size
    legendas = []
    legendas.append(pil_text_clip(TEXTO_MENINA, dur_menina, w, h,
                                  fontsize=48, color=(255,255,255),
                                  stroke_color=(0,0,0), stroke_width=3, margin=18))
    legendas.append(pil_text_clip(TEXTO_MENINOS, dur_meninos, w, h,
                                  fontsize=48, color=(255,255,255),
                                  stroke_color=(0,0,0), stroke_width=3, margin=18))
    legenda_clip = concatenate_videoclips(legendas)

    video_com_legenda = CompositeVideoClip([video_core, legenda_clip])

    print("[5/6] Montando trilha final...")
    # Música de fundo
    if Path(MUSIC_PATH).exists():
        music = AudioFileClip(MUSIC_PATH).volumex(0.25)
    else:
        # criar música sintética do mesmo tamanho do vídeo (ou narração)
        target_dur = video_com_legenda.duration
        music = synthetic_music(target_dur).volumex(0.25)

    if narracao:
        final_audio = CompositeAudioClip([music, narracao.volumex(1.2)])
    else:
        final_audio = music

    video_final = video_com_legenda.set_audio(final_audio)

    # Garante <= 10s
    video_final = clamp_duration(video_final, MAX_DURATION)

    print("[6/6] Exportando...")
    # Exporta com H.264 + AAC
    video_final.write_videofile(
        OUTPUT_PATH,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        threads=4,
        verbose=False,
        logger=None
    )
    print("✅ Vídeo gerado com sucesso:", OUTPUT_PATH)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Estratégia de fallback extra: se algo inesperado ocorrer,
        # tentamos ao menos exportar um vídeo simples com música sintética + legenda completa.
        print("⚠️ Falha no fluxo principal:", e)
        print("➡️ Iniciando fallback simples...")

        try:
            img_path = find_image_fallback(IMG_PATH)
            base = ImageClip(img_path).resize(height=V_RES).set_duration(6.0)
            w, h = base.size
            legenda = pil_text_clip(
                TEXTO_MENINA + " " + TEXTO_MENINOS, 6.0, w, h,
                fontsize=48, color=(255,255,255), stroke_color=(0,0,0), stroke_width=3
            )
            music = AudioFileClip(MUSIC_PATH).volumex(0.25) if Path(MUSIC_PATH).exists() else synthetic_music(6.0).volumex(0.25)
            video = CompositeVideoClip([base.fx(vfx.resize, 1.02), legenda]).set_audio(music)
            video = clamp_duration(video, MAX_DURATION)
            video.write_videofile(
                OUTPUT_PATH,
                fps=24,
                codec="libx264",
                audio_codec="aac",
                threads=4,
                verbose=False,
                logger=None
            )
            print("✅ Vídeo (fallback) gerado com sucesso:", OUTPUT_PATH)
        except Exception as e2:
            print("❌ Fallback também falhou:", e2)
            print("Por favor, verifique se há uma imagem .png/.jpg na pasta e tente novamente.")
