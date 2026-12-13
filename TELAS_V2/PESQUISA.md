# VID&A · Pesquisa (16/11/2026)

*Pesquisa feita pelo Claude na internet em 16/11/2026, para o redesenho do VID&A (TELAS_V2). Ela vai mais fundo que o dossiê antigo, que só citava ComfyUI, G'MIC, Runway, Kling e GIMP. O limite de buscas da sessão acabou antes de alguns temas; o que ficou de fora está no fim.*

## 1. Editores de vídeo (concorrentes e fontes de ferramenta)

| Fonte | O que aprendi | Onde entra no VID&A |
|---|---|---|
| [Shotcut: lista completa de recursos](https://shotcut.org/features/) | Editor livre, com keyframes em filtros e transições (modo simples e avançado). Tem Estabilizar como trabalho de análise com opção de duas passagens, três tipos de chave de cor, filtros de reflexo verde (key spill), rodas de cor, LUT, escopos de vídeo e rastreador de movimento. | Tela 04: chave de cor com "tirar o reflexo verde", estabilizar em duas passagens, keyframes simples por padrão. |
| [Kdenlive: introdução (documentação)](https://docs.kdenlive.org/en/getting_started/introduction.html) e [Kdenlive 22.08](https://kdenlive.org/news/releases/22.08.0/) | Usa o MLT e o FFmpeg. Edita 4K em PC fraco com proxy (cópia leve). Copia e cola keyframes entre clipes. A legenda tem estilo (fonte, contorno, sombra). A transcrição automática dele usa modelo de fala. | Tela 02/03: proxy 540×960 e original intacto. Tela 03: legenda com estilo; a transcrição fica de fora porque exigiria modelo. |
| [DaVinci Resolve 20: notas da versão](https://www.blackmagicdesign.com/support/content/readme/b2ed24d7ddaf4ed9a639be3a63e7f484) e [Puget Systems: hardware para Resolve](https://www.pugetsystems.com/solutions/video-editing-workstations/davinci-resolve/hardware-recommendations) | Magic Mask e redução de ruído com IA são do Neural Engine, e as fontes divergem sobre a versão grátis ter o Magic Mask. O Fusion pede 16 a 32 GB de RAM e placa com 2 a 4 GB. No Fusion, o processador rápido conta mais que o número de núcleos. | Mostra o que não dá para copiar no PC do doug: máscara por IA e Fusion pesado. O VID&A usa o pincel do CIS, processa em blocos e respeita o teto de RAM. |
| [Natron: site oficial](https://natrongithub.github.io/) e [Natron na Wikipédia](https://en.wikipedia.org/wiki/Natron_(software)) | Compositor livre por nós, com rotoscopia (máscaras animadas por formas) e rastreador 2D e planar. Licença GPL. | A receita em passos encadeados vem daqui. A licença GPL é a razão de reproduzir o efeito medido sem copiar o código. |
| [CapCut desktop: legendas automáticas](https://capcut.com/desktop/captions-for-video) e [CapCut: reconhecer legendas (ajuda)](https://www.capcut.com/help/how-to-recognise-subtitles) | A legenda automática e as funções de IA pedem internet. Há modelos de legenda com palavra destacada. O plano grátis tem limites de exportação. | O VID&A funciona offline. O modo simples (pedido em palavras) cobre o "fácil" do CapCut sem nuvem. |
| [Runway: preços](https://runway.com/pricing) e [Runway Gen-4: análise (invideo)](https://invideo.io/blog/runway-gen-4-ai-video-generator/) | Vídeo gerado por créditos (cerca de 5 a 12 créditos por segundo), clipes de 5 a 10 s, sem som, tudo na nuvem. Recebe um quadro de referência e mantém o visual. | Confirma que gerar vídeo do zero exige modelo grande na nuvem. A versão 1 do VID&A é honesta: edita, anima recortes e replica efeitos medidos. |

## 2. Técnicas sem modelo (o que o grafo pode reproduzir)

| Fonte | O que aprendi | Onde entra no VID&A |
|---|---|---|
| [vid.stab (GitHub, Georg Martius)](https://github.com/georgmartius/vid.stab) e [FFmpeg Cookbook: estabilização](https://ffmpeg-cookbook.pages.dev/en/articles/video-stabilization) | Estabilização em 2 passagens: `vidstabdetect` grava os movimentos num arquivo .trf e `vidstabtransform` corrige. Os ajustes principais são tremor (shakiness), suavidade, zoom e zoom ótimo. Se a taxa de quadros mudar, tem de mudar nas duas passagens. O `deshake` faz em uma passagem, com resultado pior. | Tela 04 e 07: "1ª análise → 2ª correção". A taxa de quadros fica fixa na entrada (tela 02). A máscara segue os movimentos gravados. |
| [FFmpeg wiki: xfade (transições)](https://trac.ffmpeg.org/wiki/Xfade) e [xfade no FFmpeg 7.1](https://ayosec.github.io/ffmpeg-filters-docs/7.1/Filters/Video/xfade.html) | Mais de 40 transições prontas (dissolver, fade, cortinas, deslizar, círculo, pixelar), com duração e início (offset), e transição própria por expressão. Existe desde o FFmpeg 4.3. | Tela 03: lista de transições em palavras. As transições por expressão viram receita do grafo, lidas por leitor próprio, sem eval. |
| [PySceneDetect: linha de comando](https://www.scenedetect.com/docs/0.6.4/cli.html) | O detector de conteúdo dá a cada quadro uma nota de 0 a 255 de diferença para o anterior e corta quando ela passa do limite (exemplos usam 27 a 30). Para fade do preto, usa o detector por brilho médio. | Tela 06: "corte quando a diferença passa de 27 (0 a 255)". Dissolver é detectado como subida gradual. A fórmula fica no grafo. |
| [OpenCV: fluxo óptico (Farneback)](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html) | O fluxo óptico denso dá o movimento de cada pixel entre dois quadros (algoritmo de Farneback, 2003), sem rede treinada. | Tela 06: mede zoom e pan da câmera na referência. Tela 07: "tremor entre quadros" como pré-filtro da nota. |
| [EbSynth: Stylizing Video by Example (CTU Praga)](https://dcgi.fel.cvut.cz/home/sykorad/ebsynth) e [Ezsynth (GitHub)](https://github.com/Trentonom0r3/Ezsynth) | Estiliza vídeo a partir de quadros-chave pintados, por síntese de textura e sem modelo gerador pré-treinado. Precisa de mais quadros-chave quando aparecem coisas novas. | Caminho futuro para "replicar estilo de animação" sem modelo. A busca de receitas já trabalha em quadros-chave, não no vídeo inteiro. |
| [Bloop Animation: os 12 princípios da animação](https://www.bloopanimation.com/the-12-principles-of-animation/) e [Pluralsight: 12 princípios](https://www.pluralsight.com/resources/blog/software-development/understanding-12-principles-animation) | Os princípios vêm de Thomas e Johnston (*The Illusion of Life*). Timing é o número de quadros entre poses. Spacing é onde o objeto fica em cada quadro: quadros juntos deixam o movimento lento, separados deixam rápido. A suavidade (slow in / slow out) é feita pelo spacing. | Tela 05: suave na entrada e na saída, arco, antecipação, esticar e achatar, "em 2s". Os espaçamentos viram fórmulas do grafo (3t² − 2t³). |

## 3. Regras de publicação, marca e procedência

| Fonte | O que aprendi | Onde entra no VID&A |
|---|---|---|
| [YouTube: divulgar conteúdo alterado ou sintético](https://support.google.com/youtube/answer/14328491) | Conteúdo realista bastante alterado ou gerado tem de ser marcado no envio. Edição pequena ou irreal não precisa. Se o criador não marcar, o YouTube pode pôr o rótulo. Marcar não reduz o alcance. | Tela 09 e 10: marca "conteúdo alterado" e aviso pronto para o CMP (19). |
| [C2PA: especificação técnica 2.2](https://c2pa.org/specifications/specifications/2.2/specs/C2PA_Specification.html) e [C2PA: explicação](https://c2pa.org/specifications/specifications/2.2/explainer/Explainer.html) | As Credenciais de Conteúdo valem para MP4. O manifesto guarda asserções (o que foi feito), declaração e assinatura. Desde a 2.1, o histórico começa com "created" ou "opened". | Tela 09: manifesto com programa, receita, origem e licença de cada peça. |

## 4. Números que viraram regra no desenho

- Corte de cena com diferença acima de 27, na escala de 0 a 255 (PySceneDetect), como ponto de partida que o grafo ajusta.
- Estabilização sempre em 2 passagens, com taxa de quadros fixa antes (vid.stab).
- Proxy e prévia leves (Kdenlive, Shotcut). A conta da bancada mostra o motivo: 1 min em 1080p são cerca de 1.800 quadros, uns 11 GB sem compressão.
- Animação "em 2s" = 12 desenhos por segundo a 24 qps (spacing e timing dos 12 princípios).

## 5. O que ficou de fora (limite de buscas da sessão)

Não pesquisei nesta sessão: as fórmulas de easing de Robert Penner, o Blender VSE, o Olive Editor, o Lottie e o formato .cube de LUT. Também não pesquisei a Lei 9.610/98 (direito autoral; texto em https://www.planalto.gov.br/ccivil_03/leis/l9610.htm), que a bancada citou e que conheço, mas não reli hoje. Ficam para a próxima rodada.
