# VID&A – criar  vídeos

## Contexto e histórico (22/11/2026)

*Escrito pelo Claude em 22/11/2026 (pedido do doug: cada trabalho na pasta do seu projeto, com contexto e histórico nela). Infraestrutura minha, não aprendizado do Nerael.*

- **Item da lista de domingo:** 10
- **Estado em 21/11 (levantamento):** parcial. 21/11: do zero lê o pedido; laço e corpus segurados desde 20/11.
- **Programa:** `C:\Users\Douglas\Downloads\VIDA - Criar Videos`
- **Trabalhos do executor ligados a este projeto:** `vida_animar3d_lote` (na fila), `vida_animar3d_lote_v2` (na fila), `vida_crescer_corpus` (religado 25/11), `vida_laco_criticos` (religado 25/11), `vida_teste_aprendido_25nov` (concluído)
- **Relatórios:** `C:\Users\Douglas\Downloads\RELATORIOS_SAIDA_CLAUDE_douglas.cavasso` (pastas com a data e o nome do projeto).

### Histórico (mais novo em cima)
- 26/11 manhã (Claude): COR PELA RECEITA (nucleo\cor_receita.py, média e desvio Lab do site; motor cena.cor_alvo; laço cor_receita/cor_forca). Teste em 4 vídeos (ferramentas\teste_cor_receita.py): 1ª versão piorou 3 de 4 (cor por quadro piscava, cor por cena criava cortes a mais, contraste esticado 2,5x serrilhava); versão final (uma cor para o vídeo todo, ganho 0,75 a 1,35, preto fica preto) EMPATOU: 0,554 x 0,553. Fica desligada de partida (BASE) e o laço liga só onde sobe. Backups motor.antes_cor_receita_26nov.py, laco_vida.antes_cor_receita_26nov.py.
- 25/11 madrugada (Claude): SOM PELA RECEITA do site (nucleo\som_receita.py: desenho do volume a cada 0,05 s, timbre em 32 faixas, batidas nos mesmos lugares; som novo, nada do áudio do site copiado). Motor plano som.receita; laço: som_receita, som_leito, som_batidas_peso, som_batida_grade (backups motor.antes_som_receita_25nov.py, laco_vida.antes_som_receita_25nov.py). 4 vídeos: 0,519 -> 0,574 (volume 0,03 -> 0,6-0,8; timbre 0,4 -> 0,9). Ficha vida_teste_som_receita_25nov mede os 24. Pedestal: corte afinado (largura 0,5), sobra linha fina em 3 de 5.
- 25/11 noite (Claude): TESTE A x B PASSOU (24 vídeos: média 0,469 → 0,504, melhor em 19, pior em 5; relatório RELATORIOS...\16NOV_vida_criar_videos\TESTE_USO_DO_APRENDIDO_25NOV.md). Laço e corpus RELIGADOS (SEGURAR\*.txt renomeados para .solto_25nov_prova_A_x_B_passou). Pá do ventilador recortada só pela madeira (ventilador.antes_comprimento_25nov.py); ventilador 0,541. Simulação do híbrido: SIMULACAO_GERADOR_HIBRIDO_25NOV.md (recomenda híbrido por peça, espera aval). Aval em Feedbacks: saidas\25nov_figura_medida\FEEDBACK_25NOV.html. Seção "10 – VID&A: acréscimos de 25/11" no documento de domingo.
- 25/11 tarde (Claude): figura medida por cena no alvo (nucleo/figura_cena.py, contraste entre cenas + GrabCut), recorte de estúdio com cabeça inteira e sem pedestal (manequim.recortar_estudio/tirar_pedestal), roupa posta na caixa medida (motor figura_caixa) e rosto da foto de identidade nos manequins de cabeça lisa (manequim.vestir_rosto). Ventilador 0,514 -> 0,538. Backups manequim.antes_estudio_25nov.py e motor.antes_caixa_25nov.py. Teste A x B liberado na fila. FALTA: ler o resultado do teste, religar laço e corpus se passar, e simular o gerador híbrido (Wan2.2 no E: em formato original).
- 25/11 (Claude, retomada pedida pelo doug): laço passou a USAR o aprendido (nucleo\aprendido.py lê a camada conhecimento_minerado do grafo; receitas de vídeos parecidos como sementes; 159 regras de conserto novas no minerador: quando o pior crítico é X, mexer primeiro no que já consertou X). Backups *.antes_aprendido_25nov.py. Teste medido A x B na fila do executor (ficha vida_teste_aprendido_25nov; resultado em RELATORIOS...\16NOV_vida_criar_videos\TESTE_USO_DO_APRENDIDO_25NOV.md). Laço e corpus continuam segurados até o teste provar melhora.
- 22/11: caminhos das fichas do executor atualizados para `E:\PROJETOS\...` depois da reorganização do E: de 21/11.
- 21/11: levantamento da lista de domingo (`21NOV_levantamento_lista_domingo\HISTORICO_DESTA_CONVERSA.md`).

Quem mexer neste projeto: acrescente uma linha no histórico acima (data + o que fez + onde ficou).
- 22/11 madrugada, PENDENTE (pedido do doug, para continuar de manhã): simular cenários do gerador híbrido (modelo retreinado + rede + grafo) e dizer se vale a pena ou se há opção melhor. A mesma avaliação, com ideias de versões melhores, vale para cada programa atual.
