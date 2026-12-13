# VID&A · criar vídeos (versão 1, 16/11/2026)

Programa escrito pelo Claude a pedido do Douglas. É um **programa fora do Nerael**: aprende num grafo próprio no formato do cérebro (contrato GEP V1) para encaixar no Nerael depois, como peça pronta. Nenhum modelo de fora dentro.

## Abrir
- Dois cliques em `VID&A.lnk` ou em `INICIAR_VIDA.bat` (pasta `C:\Users\Douglas\Downloads\VIDA - Criar Videos\`).
- Abre numa janela própria do Windows (pywebview do HIPNO·LAB; sem ele, Edge em modo aplicativo). Fechou a janela, o servidor fecha.
- Servidor: `http://127.0.0.1:8784` (só o próprio PC).

## Os 3 modos (iguais aos do CIS)
1. **Réplica:** Replicar → escolha um vídeo do PixVerse → "Replicar com as minhas fotos" (ou com as fotos dele, só para estudo).
2. **Clonar por vídeo/imagem:** importe um vídeo seu de referência → Replicar → "Clonar de um vídeo meu" → o VID&A mede e aplica nas suas fotos.
3. **Do zero:** escreva o pedido no Início e clique em Fazer. O VID&A mostra o plano e o que assumiu antes de rodar.

## Peças por dentro
| Peça | Arquivo | De onde vem |
|---|---|---|
| Leitor do pedido (PT, EN, ZH; linha do tempo, papel de cada @image, câmera, transições, som, proibições) | `nucleo\composicao.py` | Claude, regras |
| Medidor de vídeo (cortes, trocas escondidas, câmera por fluxo óptico, paleta, ritmo, batidas) | `nucleo\medir.py` | Claude + detectores do MCR-META V3 (padrões em dados massivos) |
| Receita (pedido x resultado, peças em ordem) | `nucleo\receita.py` | Claude |
| Motor (câmera, profundidade 2,5D, figura sobre cenário por GrabCut, 8 transições, cor, texto, som sintetizado; placa de vídeo NVENC ou processador) | `nucleo\motor.py` | Claude |
| Criatividade separada do cérebro (P22 construtor por restrições, P23 mistura conceitual, P16 novidade) | `nucleo\criatividade.py` | Mesa Criativa do Nerael, `FORJA\MAPA_RECONEXAO\MESA_OCIOSA\GITHUB_V1\programas4.py` |
| Grafo de aprendizado | `nucleo\grafo.py` → `E:\NERAEL_GEP\vida.gep.sqlite` | contrato GEP V1 (`FORJA\CONTRATO_GRAFO_PROGRAMAS\gep.py`) |
| Vaga de processo pesado | `nucleo\trava.py` → `FORJA\TRAVA_PROCESSO_PESADO.json` | mesma regra do executor |
| Cópias de reserva das peças emprestadas | `nucleo\copia_pecas\` (sha em MANIFESTO_SHA256.txt) | só usadas se a fonte sumir |

## Pastas de dados
- Corpus do PixVerse: `E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE\`
- Importados, saídas numeradas (`0001_...mp4` + `.json` com plano, relatório e nota), medições: `E:\PROJETOS NERAEL\10 - VID&A (videos)\`
- Configurações: `E:\PROJETOS NERAEL\10 - VID&A (videos)\config_vida.json`

## Ferramentas
- `ferramentas\baixar_corpus.py`: baixa o corpus a partir de `fichas_meta.json`.
- `ferramentas\estudar_corpus.py`: mede e lê todos os vídeos do corpus e grava no grafo (teto de 3 GB de RAM por `paginacao.py`).
- `testes\bancada_ataque.py`: 71 ataques num servidor de teste (porta livre, pastas, grafo e trava de teste).
- `testes\estresse_200.py`: ~200 cenários (planos sorteados, imagens esquisitas, pedidos tortos, vídeos sintéticos com gabarito, criatividade e grafo).

## Movimento de verdade (26/11/2026): grafo primeiro, modelo aberto de reserva
- Decisão do doug (26/11): os modelos de fora servem por hora, até o grafo do VID&A aprender a fazer os mesmos efeitos.
- Início → "Movimento real (o pedido vira vídeo)" ou "Animar a 1ª foto escolhida". Rota: `POST /api/gerar_modelo {pedido, imagem?, formato?, passos?, quadros?, guia?, semente?, forcar?}`.
- `nucleo\gerador.py` decide por efeito (nó `efeito_*` no grafo): o grafo faz se já passou no portão (nota dele ≥ 90 % da do modelo, 3+ notas de cada); senão o Wan2.2-TI2V-5B (Apache-2.0) faz, em `E:\PROJETOS\_COMUM\MOTOR_VIDEO_ABERTO`, com a vaga pesada. Cada vídeo vira episódio no grafo com pedido, regulagens, movimento medido (fluxo óptico) e esqueleto (DWPose). A nota em Avaliar alimenta o portão.
- Na 3060: 2 s em 832x480 com 30 passos leva ~7 min (pico 11,6 GB na placa). 720p é possível, bem mais lento.

## Limite honesto
Sem modelo gerador, o VID&A não inventa movimento de pessoa nem troca roupa mantendo o rosto (isso o PixVerse faz com Seedance/V6/Kling na nuvem). Ele refaz a **receita** desses vídeos com as suas fotos: tempo, câmera, transições, cor, ritmo, papel de cada foto, figura no cenário e som.
