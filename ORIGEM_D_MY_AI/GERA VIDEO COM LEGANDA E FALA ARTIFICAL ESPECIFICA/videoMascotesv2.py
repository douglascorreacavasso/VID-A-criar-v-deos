import os, sys, subprocess

# ========= AUTO-INSTALAR DEPENDÊNCIAS =========

from PIL import Image
if not hasattr(Image, 'ANTIALIAS'):  # compatibilidade Pillow >=10
    Image.ANTIALIAS = Image.Resampling.LANCZOS

try:
    from gtts import gTTS
    from moviepy.editor import *
except ImportError:
    print("🔄 Instalando dependências (gTTS, moviepy)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "gTTS", "moviepy"])
    from gtts import gTTS
    from moviepy.editor import *

# ========= CONFIGURAÇÕES =========
IMG_PATH = "mascotes.png"   # imagem dos mascotes
MUSIC_PATH = "musica.mp3"   # opcional
OUTPUT_PATH = "video_mascotes.mp4"

# Textos
texto_menina = "Contamos com você para avaliar o nosso atendimento,"
texto_meninos = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# ========= GERAR ÁUDIOS =========
print("[1/5] Gerando falas com gTTS...")
tts_menina = gTTS(texto_menina, lang='pt', tld='com.br')
tts_menina.save("voz_menina.mp3")

tts_meninos = gTTS(texto_meninos, lang='pt', tld='com.br')
tts_meninos.save("voz_meninos.mp3")

# ========= ÁUDIO =========
print("[2/5] Montando narração...")
audio_menina = AudioFileClip("voz_menina.mp3")
audio_meninos = AudioFileClip("voz_meninos.mp3")
narracao = concatenate_audioclips([audio_menina, audio_meninos])

# ========= VÍDEO (efeitos sincronizados) =========
print("[3/5] Criando clipes de imagem...")

# Base da imagem
mascotes = ImageClip(IMG_PATH).resize(height=720)

# Zoom suave para fala da menina
clip_menina = mascotes.set_duration(audio_menina.duration).fx(vfx.resize, 1.05)

# Balanço horizontal para fala dos meninos
clip_meninos = mascotes.set_duration(audio_meninos.duration).fx(vfx.scroll, w=20, h=0, x_speed=5, y_speed=0)

# Concatenar
video_core = concatenate_videoclips([clip_menina, clip_meninos])

# ========= TEXTO NA TELA =========
print("[4/5] Adicionando legendas...")
txt_menina = TextClip(texto_menina, fontsize=45, color='white', font="Arial-Bold", stroke_color="black", stroke_width=2, method="caption", size=(1200, None)).set_position(("center","bottom")).set_duration(audio_menina.duration)
txt_meninos = TextClip(texto_meninos, fontsize=45, color='white', font="Arial-Bold", stroke_color="black", stroke_width=2, method="caption", size=(1200, None)).set_position(("center","bottom")).set_duration(audio_meninos.duration)

video_core = CompositeVideoClip([
    concatenate_videoclips([clip_menina.set_audio(audio_menina), clip_meninos.set_audio(audio_meninos)]),
    concatenate_videoclips([txt_menina, txt_meninos])
])

# ========= ÁUDIO FINAL =========
if os.path.exists(MUSIC_PATH):
    music = AudioFileClip(MUSIC_PATH).volumex(0.25)
    final_audio = CompositeAudioClip([music, narracao.volumex(1.2)])
else:
    final_audio = narracao

video_final = video_core.set_audio(final_audio)

# ========= EXPORTAR =========
print("[5/5] Exportando vídeo final...")
video_final.write_videofile(
    OUTPUT_PATH,
    fps=24,
    codec="libx264",
    audio_codec="aac"
)

print("✅ Vídeo gerado com sucesso:", OUTPUT_PATH)
