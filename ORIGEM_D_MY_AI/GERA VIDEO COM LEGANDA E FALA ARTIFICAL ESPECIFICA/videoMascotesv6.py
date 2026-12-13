# Versão 6 - Video Mascotes com TTS híbrido (Realista -> gTTS -> pyttsx3) e melhorias
# Combina as funcionalidades das versões 4 e 5, com uma pipeline de TTS mais robusta.

import os, sys, subprocess
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageFont
import time

# ===== COMPATIBILIDADE PILLOW (ANTIALIAS) =====
# Garante que Image.ANTIALIAS seja definido para compatibilidade com versões mais recentes da Pillow.
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

# ===== AUTO-INSTALAR DEPENDÊNCIAS =====
# Tenta importar as bibliotecas e as instala automaticamente se não estiverem presentes.
try:
    from moviepy.editor import (
        ImageClip, AudioFileClip, concatenate_videoclips,
        CompositeVideoClip, CompositeAudioClip, TextClip, vfx
    )
    import requests
    import openai
    from gtts import gTTS
    import pyttsx3
except ImportError:
    print("🔄 Instalando dependências (moviepy, openai, gTTS, pyttsx3, requests)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", 
                           "moviepy", "openai", "gtts", "pyttsx3", "requests"])
    from moviepy.editor import (
        ImageClip, AudioFileClip, concatenate_videoclips,
        CompositeVideoClip, CompositeAudioClip, TextClip, vfx
    )
    import requests
    import openai
    from gtts import gTTS
    import pyttsx3

# ===== CONFIGURAÇÕES GERAIS =====
IMG_PATHS = ["mascotes.png", "imagem.png"] # Possíveis nomes para a imagem dos mascotes
MUSIC_PATH = "musica.mp3"                 # Caminho para a música de fundo opcional
OUTPUT_PATH = "video_mascotes_v6.mp4"       # Nome do arquivo de saída
FPS = 24                                  # Taxa de quadros por segundo para o vídeo

# Textos para o TTS e legendas
texto_menina = "Contamos com você para avaliar o nosso atendimento,"
texto_meninos = "Sua avaliação é muito importante e deixará o nosso coração quentinho."

# AVISO: É necessário definir as variáveis de ambiente com as chaves de API para usar os modelos realistas.
# Exemplo (no terminal): export OPENAI_API_KEY='sua_chave_aqui'

# ===== SELEÇÃO E AJUSTE DA IMAGEM =====
def get_image():
    """
    Busca automaticamente por arquivos de imagem predefinidos.
    Se não encontrar, abre uma janela para seleção manual.
    Ajusta o tamanho da imagem para otimizar o desempenho.
    """
    path = None
    for p in IMG_PATHS:
        if os.path.exists(p):
            path = p
            print(f"✅ Imagem '{p}' encontrada automaticamente.")
            break
    if not path:
        print("⚠️ Nenhuma imagem encontrada, abrindo seletor de arquivos...")
        root = tk.Tk()
        root.withdraw()
        path = filedialog.askopenfilename(title="Selecione a imagem dos mascotes",
                                          filetypes=[("Imagens", "*.png;*.jpg;*.jpeg")])
        if not path:
            raise FileNotFoundError("❌ Nenhuma imagem foi selecionada. Abortando.")

    # Converte a imagem para PNG se o formato não for suportado pela moviepy.
    ext = os.path.splitext(path)[1].lower()
    if ext not in [".png", ".jpg", ".jpeg"]:
        print(f"🔄 Convertendo imagem para PNG...")
        im = Image.open(path)
        path_temp = "mascotes_temp.png"
        im.save(path_temp, "PNG")
        path = path_temp

    # Checa e ajusta o tamanho da imagem para um bom desempenho.
    im = Image.open(path)
    w, h = im.size
    if w > 1920 or h > 1080:
        print("⚠️ Imagem muito grande, redimensionando para 1080p...")
        im = im.resize((1920, 1080), Image.ANTIALIAS)
        path_resized = "mascotes_resized.png"
        im.save(path_resized)
        return path_resized
    return path

# ===== GERAR FALAS COM CADEIA DE FALLBACK =====
def gerar_tts(texto, filename, voice_openai="alloy", voice_elevenlabs="21m00Tcm4TlvDq8ikWAM"):
    """
    Tenta gerar áudio usando a seguinte sequência de motores de TTS:
    1. OpenAI TTS (API paga, requer chave)
    2. ElevenLabs (API paga, requer chave)
    3. gTTS (API gratuita, requer internet)
    4. pyttsx3 (offline, voz sintética)
    """
    # Tenta OpenAI TTS
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if api_key:
            print(f"🔊 Usando OpenAI TTS para {filename}...")
            client = openai.OpenAI(api_key=api_key)
            start_time = time.time()
            response = client.audio.speech.with_streaming_response.create(
                model="gpt-4o-mini-tts",
                voice=voice_openai,
                input=texto
            )
            with open(filename, "wb") as f:
                for chunk in response.iter_bytes():
                    f.write(chunk)
            print(f"✅ OpenAI TTS concluído em {time.time() - start_time:.2f}s.")
            return True
        else:
            print("➡️ Chave da API OpenAI não encontrada. Pulando para o próximo.")
    except Exception as e:
        print(f"❌ Falha no OpenAI TTS: {e}. Tentando próximo...")
        
    # Tenta ElevenLabs
    try:
        api_key = os.getenv("ELEVEN_API_KEY")
        if api_key:
            print(f"🔊 Usando ElevenLabs TTS para {filename}...")
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_elevenlabs}"
            headers = {"xi-api-key": api_key, "Content-Type": "application/json"}
            data = {"text": texto, "voice_settings": {"stability": 0.4, "similarity_boost": 0.8}}
            start_time = time.time()
            resp = requests.post(url, headers=headers, json=data)
            resp.raise_for_status() # Lança um erro para códigos de status HTTP ruins
            with open(filename, "wb") as f:
                f.write(resp.content)
            print(f"✅ ElevenLabs TTS concluído em {time.time() - start_time:.2f}s.")
            return True
        else:
            print("➡️ Chave da API ElevenLabs não encontrada. Pulando para o próximo.")
    except Exception as e:
        print(f"❌ Falha no ElevenLabs TTS: {e}. Tentando próximo...")

    # Tenta gTTS
    try:
        print(f"🔊 Usando gTTS para {filename}...")
        start_time = time.time()
        gTTS(texto, lang="pt", tld="com.br").save(filename)
        print(f"✅ gTTS concluído em {time.time() - start_time:.2f}s.")
        return True
    except Exception as e:
        print(f"❌ Falha no gTTS: {e}. Tentando próximo...")

    # Tenta pyttsx3 (offline)
    try:
        print(f"🔊 Usando pyttsx3 (offline) para {filename}...")
        start_time = time.time()
        engine = pyttsx3.init()
        engine.save_to_file(texto, filename)
        engine.runAndWait()
        print(f"✅ pyttsx3 concluído em {time.time() - start_time:.2f}s.")
        return True
    except Exception as e:
        print(f"❌ Falha no pyttsx3: {e}.")
        return False
        
    return False

# ===== TEXTO COM PIL (fallback sem ImageMagick) =====
def make_text_image(text, filename="temp_text.png"):
    """
    Cria uma imagem com o texto da legenda. Usado como fallback.
    """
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
    try:
        print("🎬 Iniciando a criação do vídeo (Versão 6)...")
        print("--------------------------------------------------")

        # ETAPA 1: Imagem
        print("[1/6] Checando e ajustando imagem...")
        img_path = get_image()

        # ETAPA 2: Geração de áudio com fallback
        print("[2/6] Gerando áudio TTS com fallback...")
        success_menina = gerar_tts(texto_menina, "voz_menina.mp3")
        success_meninos = gerar_tts(texto_meninos, "voz_meninos.mp3")
        
        if not success_menina or not success_meninos:
            raise RuntimeError("❌ Falha crítica: Não foi possível gerar áudio para um ou ambos os textos.")
            
        audio_menina = AudioFileClip("voz_menina.mp3")
        audio_meninos = AudioFileClip("voz_meninos.mp3")
        
        # ETAPA 3: Clipes de vídeo com efeitos
        print("[3/6] Preparando clipes de vídeo e efeitos...")
        mascotes_clip = ImageClip(img_path).resize(height=720)
        
        # ====================================================================
        # AVISO IMPORTANTE SOBRE ANIMAÇÃO DE PERSONAGENS E BOCAS
        # --------------------------------------------------------------------
        # O pedido de animar os personagens e a boca deles de forma natural 
        # é uma funcionalidade muito avançada para o moviepy e o Pillow.
        # Estas bibliotecas tratam a imagem como um todo. Para animação 
        # de partes específicas (como braços, pernas ou a boca), seria
        # necessário:
        #
        # 1. Separar cada parte do corpo em camadas de imagem (muito complexo).
        # 2. Mover cada camada individualmente em sincronia com o áudio.
        # 3. Mapear fonemas do áudio para expressões faciais (lip-sync), 
        #    o que exige modelos de IA específicos ou imagens pré-renderizadas.
        #
        # O script atual pode apenas aplicar efeitos na imagem inteira, 
        # como zoom e movimento. A animação que você vê abaixo é um 
        # exemplo de um efeito simples na imagem completa.
        # ====================================================================

        # Efeito de zoom suave para a fala da menina
        clip_menina = mascotes_clip.set_duration(audio_menina.duration).fx(vfx.resize, 1.05)
        # Efeito de movimento horizontal para a fala dos meninos
        clip_meninos = mascotes_clip.set_duration(audio_meninos.duration).fx(vfx.scroll, w=20, h=0, x_speed=5, y_speed=0)

        # ETAPA 4: Legendas
        print("[4/6] Gerando legendas...")
        try:
            txt_menina = TextClip(texto_menina, fontsize=45, color="white", font="Arial-Bold",
                                  stroke_color="black", stroke_width=2, method="caption", size=(1200, None))\
                .set_position(("center", "bottom")).set_duration(audio_menina.duration)
            txt_meninos = TextClip(texto_meninos, fontsize=45, color="white", font="Arial-Bold",
                                   stroke_color="black", stroke_width=2, method="caption", size=(1200, None))\
                .set_position(("center", "bottom")).set_duration(audio_meninos.duration)
        except Exception as e:
            print(f"⚠️ Falha ao criar legendas com TextClip: {e}. Usando fallback com PIL.")
            t1 = make_text_image(texto_menina, "legenda1.png")
            t2 = make_text_image(texto_meninos, "legenda2.png")
            txt_menina = ImageClip(t1).set_duration(audio_menina.duration).set_position(("center", "bottom"))
            txt_meninos = ImageClip(t2).set_duration(audio_meninos.duration).set_position(("center", "bottom"))

        # ETAPA 5: Montagem final
        print("[5/6] Montando vídeo e áudio finais...")
        video_core = concatenate_videoclips([clip_menina.set_audio(audio_menina), clip_meninos.set_audio(audio_meninos)])
        legendas_clip = concatenate_videoclips([txt_menina, txt_meninos])
        
        video_final = CompositeVideoClip([video_core, legendas_clip])
        
        # Adiciona música de fundo se existir
        if os.path.exists(MUSIC_PATH):
            music = AudioFileClip(MUSIC_PATH).volumex(0.25)
            final_audio = CompositeAudioClip([music, video_final.audio])
            video_final = video_final.set_audio(final_audio)

        # ETAPA 6: Exportação
        print("[6/6] Exportando vídeo...")
        video_final.write_videofile(OUTPUT_PATH, fps=FPS, codec="libx264", audio_codec="aac")
        print("--------------------------------------------------")
        print(f"✅ Vídeo gerado com sucesso: {OUTPUT_PATH}")

    except Exception as e:
        print(f"❌ Ocorreu um erro: {e}")
        sys.exit(1)

# Ponto de entrada do script
if __name__ == "__main__":
    main()
