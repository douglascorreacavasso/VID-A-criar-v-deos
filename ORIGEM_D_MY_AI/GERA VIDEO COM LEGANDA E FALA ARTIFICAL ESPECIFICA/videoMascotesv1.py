from gtts import gTTS
from moviepy.editor import *
import os

# ========= CONFIGURAÇÕES =========
# Caminho da imagem dos mascotes
IMG_PATH = "mascotes.png"   # coloque o nome do arquivo da imagem aqui
# Música de fundo (coloque um MP3 na mesma pasta ou deixe None para usar só a narração)
MUSIC_PATH = "musica.mp3"   # opcional

# Saída final
OUTPUT_PATH = "video_mascotes.mp4"

# ========= TEXTOS =========
texto_menina = "Contamos com você para avaliar o nosso atendimento,"
texto_meninos = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# ========= GERAR ÁUDIOS =========
print("[1/4] Gerando falas com gTTS...")

tts_menina = gTTS(texto_menina, lang='pt', tld='com.br')
tts_menina.save("voz_menina.mp3")

tts_meninos = gTTS(texto_meninos, lang='pt', tld='com.br')
tts_meninos.save("voz_meninos.mp3")

# ========= CARREGAR ARQUIVOS =========
print("[2/4] Montando narração...")

audio_menina = AudioFileClip("voz_menina.mp3")
audio_meninos = AudioFileClip("voz_meninos.mp3")
narracao = concatenate_audioclips([audio_menina, audio_meninos])

# ========= CARREGAR IMAGEM =========
print("[3/4] Criando vídeo...")

mascotes = ImageClip(IMG_PATH).set_duration(narracao.duration)

# Música de fundo
if os.path.exists(MUSIC_PATH):
    music = AudioFileClip(MUSIC_PATH).volumex(0.2)
    final_audio = CompositeAudioClip([music, narracao.volumex(1.2)])
else:
    final_audio = narracao

# Efeito de zoom leve
video = mascotes.resize(height=720).fx(vfx.resize, 1.05).set_audio(final_audio)

# ========= EXPORTAR =========
print("[4/4] Exportando vídeo final...")

video.write_videofile(
    OUTPUT_PATH,
    fps=24,
    codec="libx264",
    audio_codec="aac"
)

print("✅ Vídeo gerado com sucesso:", OUTPUT_PATH)
