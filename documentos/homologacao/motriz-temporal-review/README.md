# VID&A × MOTRIZ: revisão temporal CPU candidata

Base VID&A 4e3e43ee9fd555350aa89119f62b8ecec389be39. Banca/Critico existentes de nucleo/criticos.py preservados integralmente; a nova API usa quatro críticos temporais originais (tempo, cortes, duração, movimento total) sem executar reconhecimento de imagem, áudio, identidade, régua CIS externa, corpus ou geração. A função original banca_video continua igual. Novos motores próprios: Medidor de Vídeo CPU 0.1.1 ([gate](https://github.com/douglascorreacavasso/MOTRIZ-Fabrica-de-Motores/commit/3d559cf7d5604ce37b8b97440aa4adf32f6776a6)) e Críticos de Vídeo CPU 0.1.0 ([gate](https://github.com/douglascorreacavasso/MOTRIZ-Fabrica-de-Motores/commit/afb471d123993f44cd9a1ca7d9155d3d2374cd0d)). Somente imports relativos qualificados; hashes no manifesto. O rastreador opcional por caixas do Medidor não é oferecido por este adaptador.

## Uso opt-in
A partir de ORIGEM_E/VIDA - Criar Videos com Python/NumPy/OpenCV já disponíveis:
- `python -B -m nucleo.revisao_sintetica entrada.json` usa recorte Banca original.
- `python -B -m nucleo.revisao_sintetica entrada.json --motriz` adiciona revisão temporal MOTRIZ.
- API `revisar(payload,motriz=True)` no mesmo módulo. Schema vida.temporal-review/1, origem "sintetica", alvo/saida cada um {frames,fps}, matrizes cinza declaradas, 2..30 frames, 8..128 px, fps 1..60, mesmo viewport. Não recebe URL, caminho de vídeo ou comando, não salva/clona/refaz vídeo. CLI lê somente JSON explícito.

Relatório preserva Banca e eventos originais; medidor CPU confere paridade do sinal/cortes. Em divergência, abstenção. Crítico CPU melhora pareamento temporal um-para-um (tolerância 0,35 s), não reutiliza evento várias vezes. F1 abaixo de 0,8 = proposta de revisão humana, não regra universal. Sem eventos em ambos, estado abstido. "advisory_refazer" é recomendação não validada do motor, não ação.

## Prova A/B
27 pares virtuais de clipes em 3 seeds / 9 famílias: cortes agrupados e invertidos, corretos, ausentes, extras, não planejados, vazio, disjuntos, duração. Os frames foram gerados por NumPy (formas e níveis cinza), e todos os cortes plantados foram recuperados pelos dois medidores. Ground truth de pareamento ótimo por DP independente dos críticos. Critério anterior: MAE F1 candidato <1e-12, redução de >=2 falsos aceites de timing, nenhum aumento de falsos pedidos de revisão. Holdout 18 pares, 16 avaliáveis e 2 abstidos por falta de evento. Baseline MAE 0,25, 8 falsos aceites, 0 falsos alarmes. Candidato MAE 0, 0 falsos aceites/0 falsos alarmes no fixture. Isso comprova o pareamento em cortes sintéticos abruptos, não avaliação criativa, qualidade audiovisual geral ou eficácia em vídeo real, fades, ruído ou pessoas.

Paridade do laudo original em 27 pares, Banca nativa e registro de 21 críticos preservados, três entradas inválidas recusadas, CLI igual à API. Screenshot de sequência (formas virtuais geradas, cortes planta-dos marcados em vermelho), receipt.json e example-review.json. Sem qualquer ação automática, perfil real, gravação, instalação ou alteração de main.

Reprodução: no diretório do programa, com dependências existentes, `python -B prova_motriz_temporal.py PASTA_ABSOLUTA_VAZIA`. Gera entrada sintética de exemplo, laudo, gráficos e comprova CLI. Não usar pasta de dados real.
