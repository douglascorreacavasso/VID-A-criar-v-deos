import os, sys, subprocess
import tkinter as tk
from tkinter import filedialog
from PIL import Image

# ========= COMPATIBILIDADE PILLOW =========
if not hasattr(Image, 'ANTIALIAS'):  # Pillow >=10
    Image.ANTIALIAS = Image.Resampling.LANCZOS

# ========= AUTO-INSTALAR DEPENDÊNCIAS =========
try:
    from gtts import gTTS
    from moviepy.editor import (
        AudioFileClip, concatenate_audioclips, concatenate_videoclips,
        CompositeAudioClip, CompositeVideoClip, ImageClip, TextClip, vfx
    )
except ImportError:
    print("🔄 Instalando dependências (gTTS, moviepy)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "gTTS", "moviepy"])
    from gtts import gTTS
    from moviepy.editor import *

try:
    import pyttsx3
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyttsx3"])
    import pyttsx3

# ========= CONFIGURAÇÕES =========
MUSIC_PATH = "musica.mp3"   # opcional
OUTPUT_PATH = "video_mascotes.mp4"

# Textos
texto_menina = "Contamos com você para avaliar o nosso atendimento,"
texto_meninos = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# ========= LOCALIZAR IMAGEM =========
print("[1/6] Checando imagem...")
IMG_PATH = None
for candidate in ["mascotes.png", "imagem.png"]:
    if os.path.exists(candidate):
        IMG_PATH = candidate
        break

if not IMG_PATH:
    print("⚠️ Nenhuma imagem mascotes/imagem encontrada, selecione manualmente...")
    root = tk.Tk()
    root.withdraw()
    file_path = filedialog.askopenfilename(
        title="Selecione a imagem dos mascotes",
        filetypes=[("Imagens", "*.png;*.jpg;*.jpeg")]
    )
    if file_path:
        # converter se não for png/jpg
        if not file_path.lower().endswith((".png", ".jpg", ".jpeg")):
            im = Image.open(file_path)
            file_path = "mascotes.png"
            im.save(file_path)
        IMG_PATH = file_path
    else:
        sys.exit("❌ Nenhuma imagem selecionada, abortando.")

# Checar tamanho da imagem
with Image.open(IMG_PATH) as im:
    w, h = im.size
    if w < 400 or h < 400:
        print("⚠️ Imagem muito pequena, será ampliada para 720p (perda de qualidade possível).")
    elif w > 4000 or h > 4000:
        print("⚠️ Imagem muito grande, será redimensionada para melhor performance.")

# ========= FUNÇÕES TTS =========
def gerar_tts_openai(texto, filename, voice="alloy"):
    """Tenta gerar voz realista com OpenAI (se houver API key)."""
    try:
        from openai import OpenAI
        client = OpenAI()
        with client.audio.speech.with_streaming_response.create(
            model="gpt-4o-mini-tts",
            voice=voice,
            input=texto
        ) as resp:
            resp.stream_to_file(filename)
        return True
    except Exception as e:
        print("❌ OpenAI TTS falhou:", e)
        return False

def gerar_tts_gtts(texto, filename):
    """Fallback com gTTS (Google)."""
    try:
        tts = gTTS(texto, lang='pt', tld='com.br')
        tts.save(filename)
        return True
    except Exception as e:
        print("❌ gTTS falhou:", e)
        return False

def gerar_tts_pyttsx3(texto, filename):
    """Fallback offline com pyttsx3."""
    try:
        engine = pyttsx3.init()
        engine.save_to_file(texto, filename)
        engine.runAndWait()
        return True
    except Exception as e:
        print("❌ pyttsx3 falhou:", e)
        return False

def gerar_audio(texto, filename, voz="alloy"):
    """Pipeline de TTS com múltiplos fallback."""
    if gerar_tts_openai(texto, filename, voz): return
    if gerar_tts_gtts(texto, filename): return
    if gerar_tts_pyttsx3(texto, filename): return
    sys.exit("❌ Nenhuma engine de TTS funcionou!")

# ========= GERAR ÁUDIOS =========
print("[2/6] Gerando TTS (duas falas)...")
gerar_audio(texto_menina, "voz_menina.mp3", voz="verse")
gerar_audio(texto_meninos, "voz_meninos.mp3", voz="alloy")

# ========= ÁUDIO =========
print("[3/6] Preparando clipes de imagem e efeitos...")
audio_menina = AudioFileClip("voz_menina.mp3")
audio_meninos = AudioFileClip("voz_meninos.mp3")

mascotes = ImageClip(IMG_PATH).resize(height=720)

# Zoom suave para fala da menina
clip_menina = mascotes.set_duration(audio_menina.duration).fx(vfx.resize, 1.05)

# Leve movimento horizontal para fala dos meninos
clip_meninos = mascotes.set_duration(audio_meninos.duration).fx(vfx.scroll, w=20, h=0, x_speed=5, y_speed=0)

video_core = concatenate_videoclips([clip_menina, clip_meninos])

# ========= TEXTO NA TELA =========
print("[4/6] Gerando legendas (PIL, sem ImageMagick)...")
txt_menina = TextClip(texto_menina, fontsize=45, color='white',
                      stroke_color="black", stroke_width=2, size=(1200,None), method="caption"
                     ).set_position(("center","bottom")).set_duration(audio_menina.duration)

txt_meninos = TextClip(texto_meninos, fontsize=45, color='white',
                      stroke_color="black", stroke_width=2, size=(1200,None), method="caption"
                     ).set_position(("center","bottom")).set_duration(audio_meninos.duration)

video_core = CompositeVideoClip([
    concatenate_videoclips([clip_menina.set_audio(audio_menina), clip_meninos.set_audio(audio_meninos)]),
    concatenate_videoclips([txt_menina, txt_meninos])
])

# ========= ÁUDIO FINAL =========
print("[5/6] Montando trilha final...")
if os.path.exists(MUSIC_PATH):
    music = AudioFileClip(MUSIC_PATH).volumex(0.25)
    final_audio = CompositeAudioClip([music, audio_menina, audio_meninos])
else:
    final_audio = concatenate_audioclips([audio_menina, audio_meninos])

video_final = video_core.set_audio(final_audio)

# ========= EXPORTAR =========
print("[6/6] Exportando...")
try:
    video_final.write_videofile(
        OUTPUT_PATH,
        fps=24,
        codec="libx264",
        audio_codec="aac"
    )
    print("✅ Vídeo gerado com sucesso:", OUTPUT_PATH)
except Exception as e:
    print("❌ Falha na exportação:", e)
