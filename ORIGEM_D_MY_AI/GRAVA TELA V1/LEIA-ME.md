# GravadorPro 🎥

Gravador de tela em MP4, estilo ApowerREC, feito em Python. Grava a tela local
(inteira ou uma região), sobrepõe a webcam, captura áudio, tem atalhos globais
e ainda grava a tela de **outra máquina** pela rede.

---

## ▶ Como usar (rápido)

1. Descompacte a pasta `GravadorPro` onde quiser.
2. Dê **duplo clique em `iniciar.bat`**.
   - Na 1ª vez ele cria o ambiente e instala tudo sozinho (demora um pouco).
   - Nas próximas, abre direto.
3. Escolha o modo, aperte **REC** (ou **F9**). Os vídeos vão pra pasta `gravacoes/`.

> Só precisa ter o **Python instalado** (python.org, marcando "Add to PATH").
> O resto o `.bat` resolve.

---

## 🎛 Modos

| Card | O que faz |
|------|-----------|
| 🖥 **Tela toda** | Grava o monitor inteiro |
| ◱ **Personalizar** | Você arrasta e seleciona uma área da tela |
| 🌐 **Remoto** | Grava a tela de outra máquina (ver abaixo) |

## ⌨ Atalhos globais (funcionam com a janela minimizada)

- **F9** — Iniciar / Parar
- **F10** — Pausar / Retomar
- **F4** — Selecionar região
- **F8** — Ligar/desligar webcam

> Atalhos globais usam a lib `keyboard`. Em alguns Windows precisa rodar o
> `.bat` **como administrador** pra eles pegarem.

---

## 🌐 Gravação remota (tela de outra máquina)

São dois lados:

**Na máquina REMOTA** (a que você quer gravar):
1. Copie a pasta pra lá também.
2. Rode `iniciar_agente_remoto.bat`.
3. Ele pede uma **senha** e uma **porta** (padrão 50007). Anote o **IP** da
   máquina (`ipconfig` no CMD).

**Na SUA máquina:**
1. Abra o `iniciar.bat`, escolha o card **Remoto**, aperte REC.
2. Informe o **IP** da máquina remota.
3. A senha/porta são as que estão em **⚙ Config** (deixe iguais às do agente).

O vídeo remoto é salvo como `REMOTO_....mp4` na sua pasta `gravacoes/`.

> ⚠ **Segurança:** o canal é simples, feito pra **rede local / VPN**. Se for
> atravessar a internet, use dentro de uma VPN tipo **Tailscale / ZeroTier /
> WireGuard** — não exponha a porta direto na internet.

---

## 🔊 Áudio

O áudio do microfone é gravado à parte e **juntado ao MP4 pelo ffmpeg**.
- Se você **tiver ffmpeg**: vídeo sai com som. (`winget install ffmpeg`)
- Se **não tiver**: o vídeo sai normal, só sem som (o programa avisa).

> Áudio do sistema (som interno) não está incluso nesta versão — só microfone.
> Ver ideias de melhoria abaixo.

---

## 🗂 Estrutura

```
GravadorPro/
├── iniciar.bat                  <- clica aqui pra usar
├── iniciar_agente_remoto.bat    <- roda na máquina remota
├── requirements.txt
├── config.json                  <- criado automaticamente
├── main.py                      <- interface
├── gravacoes/                   <- seus MP4 saem aqui
└── core/
    ├── config.py                <- configurações
    ├── gravador.py              <- captura tela + webcam + áudio + mux
    ├── seletor_regiao.py        <- overlay de seleção de área
    ├── atalhos.py               <- atalhos globais
    ├── remoto_agente.py         <- servidor (máquina remota)
    └── remoto_cliente.py        <- cliente (sua máquina)
```

---

## 💡 Ideias de melhoria (do próximo nível)

Coisas que dá pra encaixar sem refazer nada, em ordem de retorno:

1. **Áudio do sistema (loopback)** — capturar o que sai nos alto-falantes,
   não só o mic. No Windows dá com `soundcard` (WASAPI loopback) ou passando
   `-f dshow -i "audio=Stereo Mix"` no ffmpeg. É o recurso que mais falta.
2. **ffmpeg embutido** — colocar o `ffmpeg.exe` dentro da pasta e apontar pra
   ele, pra nunca depender de instalação. Áudio funciona "de fábrica".
3. **Codec H.264 real** — hoje uso `mp4v` (compatível em qualquer lugar, mas
   arquivo maior). Trocar pra `avc1`/NVENC via ffmpeg deixa o arquivo bem menor
   e usa a GPU (grava em 60fps sem travar).
4. **Anotação na tela (F9 do original)** — desenhar setas/retângulos por cima
   enquanto grava. Dá pra fazer com um overlay `Toplevel` transparente + canvas.
5. **Bandeja do sistema (system tray)** — minimizar pro ícone perto do relógio
   e controlar tudo por atalho. Lib `pystray`.
6. **Contagem regressiva 3-2-1** antes de começar, tipo os gravadores pro.
7. **Agendador** (igual o "Agendador de Tarefas" do print) — começar/parar em
   horário marcado. É só um `threading.Timer`.
8. **Vários agentes remotos ao mesmo tempo** — gravar 2-3 máquinas em paralelo
   (o cliente já é isolado por thread, dá pra instanciar N).
9. **Preview ao vivo** da tela remota antes de gravar.
10. **GIF / corte rápido** no final da gravação.

> Minha recomendação honesta de prioridade: **1 → 2 → 3**. Esses três resolvem
> as duas maiores lacunas reais (som do sistema e tamanho do arquivo). O resto
> é polimento.

---

## ⚠ Limitações honestas

- Testei aqui todo o **pipeline de encode MP4**, o **protocolo remoto**
  (socket/auth/frames) e o **overlay de webcam** — tudo passou. Mas **GUI,
  webcam física, mic e atalhos globais dependem do seu Windows** e não pude
  testar no meu ambiente. Se algo não abrir, me manda o erro exato.
- Regravação em telas com **DPI/escala alta** (150%, 4K) pode capturar em
  resolução diferente da esperada — se acontecer, ajusto o tratamento de DPI.
- `mp4v` gera arquivo maior que H.264 (ver ideia nº 3).
