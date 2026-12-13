# Versão 4 - Video Mascotes com TTS híbrido, fallback e melhorias
# (arquivo regenerado pois link anterior expirou)
# O código completo já foi gerado na etapa anterior, aqui apenas regravamos para novo download.

import os, sys, subprocess
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageFont

# ===== COMPATIBILIDADE PILLOW (ANTIALIAS) =====
from PIL import Image
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

# ===== AUTO-INSTALAR DEPENDÊNCIAS =====
try:
    from moviepy.editor import (
        ImageClip, AudioFileClip, concatenate_videoclips,
        CompositeVideoClip, CompositeAudioClip, TextClip, vfx
    )
except ImportError:
    print("🔄 Instalando dependências moviepy...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "moviepy"])
    from moviepy.editor import (
        ImageClip, AudioFileClip, concatenate_videoclips,
        CompositeVideoClip, CompositeAudioClip, TextClip, vfx
    )

# ===== CONFIGURAÇÕES =====
IMG_PATHS = ["mascotes.png", "imagem.png"]
MUSIC_PATH = "musica.mp3"
OUTPUT_PATH = "video_mascotes_v4.mp4"

texto_menina = "Contamos com você para avaliar o nosso atendimento,"
texto_meninos = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# ===== SELEÇÃO E AJUSTE DA IMAGEM =====
def get_image():
    path = None
    for p in IMG_PATHS:
        if os.path.exists(p):
            path = p
            break
    if not path:
        root = tk.Tk()
        root.withdraw()
        path = filedialog.askopenfilename(title="Selecione a imagem dos mascotes",
                                          filetypes=[("Imagens", "*.png;*.jpg;*.jpeg")])
    if not path:
        raise FileNotFoundError("Nenhuma imagem foi selecionada.")

    # conversão para PNG se necessário
    ext = os.path.splitext(path)[1].lower()
    if ext not in [".png", ".jpg", ".jpeg"]:
        im = Image.open(path)
        path = "mascotes.png"
        im.save(path, "PNG")

    # checar tamanho
    im = Image.open(path)
    w, h = im.size
    if w < 400 or h < 400:
        print("⚠️ Imagem muito pequena, pode ficar borrada no vídeo.")
    if w > 1920 or h > 1080:
        print("⚠️ Imagem muito grande, será redimensionada para 1080p.")
        im = im.resize((1920, 1080), Image.ANTIALIAS)
        path = "mascotes_resized.png"
        im.save(path)

    return path

# ===== GERAR FALAS =====
def gerar_tts(texto, filename, voice="pt-BR"):
    """
    Tenta gerar áudio em várias camadas:
    1. OpenAI TTS (se houver chave API)
    2. ElevenLabs
    3. gTTS
    4. pyttsx3 (offline)
    """
    try:
        import openai
        if os.getenv("OPENAI_API_KEY"):
            print(f"🔊 Usando OpenAI TTS para {filename}...")
            from pathlib import Path
            response = openai.audio.speech.create(
                model="gpt-4o-mini-tts",
                voice="alloy",
                input=texto
            )
            with open(filename, "wb") as f:
                f.write(response.getbuffer())
            return filename
    except Exception as e:
        print("➡️ OpenAI TTS indisponível:", e)

    try:
        if os.getenv("ELEVEN_API_KEY"):
            print(f"🔊 Usando ElevenLabs TTS para {filename}...")
            import requests
            url = "https://api.elevenlabs.io/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM"
            headers = {"xi-api-key": os.getenv("ELEVEN_API_KEY")}
            data = {"text": texto, "voice_settings": {"stability": 0.4, "similarity_boost": 0.8}}
            resp = requests.post(url, headers=headers, json=data)
            with open(filename, "wb") as f:
                f.write(resp.content)
            return filename
    except Exception as e:
        print("➡️ ElevenLabs TTS indisponível:", e)

    try:
        print(f"🔊 Usando gTTS para {filename}...")
        from gtts import gTTS
        gTTS(texto, lang="pt", tld="com.br").save(filename)
        return filename
    except Exception as e:
        print("➡️ gTTS falhou:", e)

    try:
        print(f"🔊 Usando pyttsx3 (offline) para {filename}...")
        import pyttsx3
        engine = pyttsx3.init()
        engine.save_to_file(texto, filename)
        engine.runAndWait()
        return filename
    except Exception as e:
        print("➡️ pyttsx3 falhou:", e)
        raise RuntimeError("Nenhuma engine de TTS funcionou!")

# ===== TEXTO COM PIL (fallback sem ImageMagick) =====
def make_text_image(text, filename="temp_text.png"):
    W, H = 1280, 200
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 45)
    except:
        font = ImageFont.load_default()
    draw.text((20, 50), text, font=font, fill="white", stroke_width=2, stroke_fill="black")
    img.save(filename)
    return filename

# ===== PIPELINE PRINCIPAL =====
def main():
    print("[1/6] Checando imagem...")
    img_path = get_image()

    print("[2/6] Gerando TTS...")
    f1 = gerar_tts(texto_menina, "voz_menina.mp3")
    f2 = gerar_tts(texto_meninos, "voz_meninos.mp3")

    audio_menina = AudioFileClip(f1)
    audio_meninos = AudioFileClip(f2)

    print("[3/6] Preparando clipes de imagem...")
    mascotes = ImageClip(img_path).resize(height=720)

    clip_menina = mascotes.set_duration(audio_menina.duration).fx(vfx.resize, 1.05)
    clip_meninos = mascotes.set_duration(audio_meninos.duration).fx(vfx.scroll, w=20, h=0, x_speed=5, y_speed=0)

    print("[4/6] Gerando legendas...")
    try:
        txt_menina = TextClip(texto_menina, fontsize=45, color="white", font="Arial-Bold",
                              stroke_color="black", stroke_width=2, method="caption", size=(1200, None))\
            .set_position(("center", "bottom")).set_duration(audio_menina.duration)
        txt_meninos = TextClip(texto_meninos, fontsize=45, color="white", font="Arial-Bold",
                               stroke_color="black", stroke_width=2, method="caption", size=(1200, None))\
            .set_position(("center", "bottom")).set_duration(audio_meninos.duration)
    except Exception as e:
        print("⚠️ Fallback: gerando legendas com PIL.")
        t1 = make_text_image(texto_menina, "legenda1.png")
        t2 = make_text_image(texto_meninos, "legenda2.png")
        txt_menina = ImageClip(t1).set_duration(audio_menina.duration).set_position(("center", "bottom"))
        txt_meninos = ImageClip(t2).set_duration(audio_meninos.duration).set_position(("center", "bottom"))

    print("[5/6] Montando trilha final...")
    video_core = concatenate_videoclips([clip_menina.set_audio(audio_menina), clip_meninos.set_audio(audio_meninos)])
    legendas = concatenate_videoclips([txt_menina, txt_meninos])

    video_final = CompositeVideoClip([video_core, legendas])

    if os.path.exists(MUSIC_PATH):
        music = AudioFileClip(MUSIC_PATH).volumex(0.25)
        final_audio = CompositeAudioClip([music, audio_menina, audio_meninos])
        video_final = video_final.set_audio(final_audio)

    print("[6/6] Exportando vídeo...")
    video_final.write_videofile(OUTPUT_PATH, fps=24, codec="libx264", audio_codec="aac")
    print("✅ Vídeo gerado com sucesso:", OUTPUT_PATH)


if __name__ == "__main__":
    main()

