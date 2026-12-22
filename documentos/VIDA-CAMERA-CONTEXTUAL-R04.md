# VID&A — seleção contextual de câmera R04

Candidato de laboratório, sem alteração da tela, versão instalada, renderização automática ou produção. Usa o planejador, o contrato de receitas, o validador, as matrizes de câmera e o GEP SQLite já existentes. A memória contextual grava indicadores de ensaios sintéticos (ID opaco, perfil, câmera, número de quadros e nota), não o conteúdo da mídia. Episódios alimentam arestas perfil → câmera no grafo. Para usar, passe um grafo separado de laboratório e ative explicitamente o opt-in.

A proposta devolve uma **cópia** do plano. Só muda a câmera de uma cena elegível e não muda duração, texto, cor, som ou transição. Câmera bloqueada é o padrão. A política se abstém diante de um perfil novo, falta de evidência, memória indisponível ou ganho inconsistente. Não houve treino de rede neural nova, edição de vídeos pessoais, nem publicação de mídia.

## Avaliação

18 cenas sintéticas de treino e 9 de reserva, com sementes **e texturas** separadas; três famílias: imóvel, panorâmica e aproximação. Todas as quatro câmeras incluídas avaliadas em cada cena. Alvos de movimento programados separadamente do motor. Métrica: SSIM gaussiano em nove quadros por cena. A avaliação executou o planejador nativo, validou os planos e aplicou as matrizes de câmera reais a quadros sintéticos via OpenCV. Na reserva, 81 quadros por braço; não foi medido tempo de codificação, áudio ou renderização MP4.

| Estratégia | SSIM médio |
| --- | ---: |
| Nativo, sem instrução de câmera | 0,60830 |
| Fixa em todas as cenas | 0,68979 |
| Aprendida (3 abstenções em 9) | 0,93119 |
| Nativo, informado sobre a câmera | 0,93119 |
| Melhor câmera medida por cena, offline | 0,93119 |

72 episódios e 12 arestas no grafo GEP, sem acrescentar observações de reserva. A prova verificou opt-in, trava de câmera, perfil desconhecido, deduplicação, preservação do plano e ausência de gravação no holdout. A melhora contra o padrão sem instrução **não** supera o planejador informado. Não promove o candidato.

## Reprodução

Abra um terminal em `ORIGEM_E/VIDA - Criar Videos`, com Python, NumPy e OpenCV. Execute:

```sh
python -m testes.bancada_camera_contextual
```

O teste usa `Grafo(':memory:')`. O executor local estava somente leitura; a execução verificada carregou em memória os módulos do commit original, incluindo o GEP oficial de reserva, e a bancada nova. OpenCV 4.12.0. O [JSON de evidência](VIDA-CAMERA-CONTEXTUAL-R04.json) contém as métricas por cena. Não foram reexecutadas as baterias amplas da aplicação nem homologados Windows, navegador, arquivos de vídeo reais ou exportação MP4.
