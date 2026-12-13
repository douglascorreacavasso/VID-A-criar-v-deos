# VID&A · Navegação entre as telas (TELAS_V2)

*Protótipo de telas feito pelo Claude em 16/11/2026, a pedido do doug. São telas de desenho, não o programa pronto. Os dados são exemplos plausíveis.*

**Fita de cima (igual em todas as 13 telas):** Início → 01 · Importar → 02 · Editar → 03 · Efeitos e cor → 04 · Animar → 05 · Replicar → 06 · Receita → 07 · Avaliar → 08 · Exportar → 09 · Grafo → 11 · Configurações → 12 · Ajuda → 13.
A tela 10 (Resultado) só abre a partir de um trabalho terminado: pela fila (09), pela disputa de notas (08) ou por um projeto pronto no Início (01).

Legenda: **→ NN** leva para a tela NN. **[ação]** faz algo na própria tela, sem trocar de tela.

| Tela | Botão | Destino |
|---|---|---|
| **01 Início** | Fazer (pedido em palavras) | → 03, que abre com o plano para conferir antes de rodar |
| | Editar um vídeo que já existe | → 02 |
| | Animar recortes | → 05 |
| | Replicar um efeito | → 06 |
| | Abrir (Reels luminária, lote incompleto) | → 08 |
| | Abrir (Tutorial CIS) | → 03 |
| | Abrir (Abertura recorte de papel) | → 06 |
| | Abrir (Vinheta HIPNO·LAB) | → 05 |
| | Ver (Unboxing exportado) | → 10 |
| | Abrir a fila | → 09 |
| | Ver o grafo | → 11 |
| | Ir para Avaliar (notas para reconferir) | → 08 |
| | Lateral: Novo / Projetos / Fila / Grafo / Ajuda | → 02 / 03 / 09 / 11 / 13 |
| **02 Importar e conferir** | Abrir na edição | → 03 (só para arquivo pronto e com origem marcada) |
| | Usar como referência | → 06 |
| | Lateral: Referência | → 06 |
| | Conferir de novo | [ação] relê os cabeçalhos |
| | Origem e licença / Pessoa real / Privacidade | [ação] marca no arquivo; sem marca o arquivo não passa |
| **03 Editar** | Fazer (modo simples) | [ação] monta o plano; Rodar executa a prévia |
| | Receita avançada | → 07 |
| | Lateral: Cor / Máscara | → 04 |
| | Lateral: Cortar, Dividir, Juntar, Transição, Legenda, Texto, Velocidade, Som | [ação] ferramenta na linha do tempo |
| | Efeitos e cor | → 04 |
| | Avaliar | → 08 |
| | Exportar | → 09 |
| **04 Efeitos e cor** | Desenhar no CIS | [ação] abre o pincel do CIS e recebe a máscara |
| | Testar em 3 quadros-chave | [ação] prévia 480p |
| | Guardar como passo da receita | → 07 |
| | Avaliar | → 08 |
| **05 Animar** | Buscar no CIS | [ação] lista os recortes do CIS |
| | Pré-visualizar | [ação] toca a 12 desenhos por segundo |
| | Técnicas replicadas | → 06 |
| | Mandar para a edição | → 03 (entra como clipe com transparência) |
| | Avaliar | → 08 |
| **06 Replicar** | Abrir como receita | → 07 |
| | Comparar às cegas | → 08 |
| | Lateral: Comparar | → 08 |
| | Guardar técnica no grafo | → 11 (só vira peso depois da nota às cegas) |
| **07 Receita avançada** | Testar em quadros-chave | [ação] busca de ordens em 6 quadros a 480p |
| | Ver no grafo | → 11 |
| | Mandar 5 finalistas para avaliar | → 08 |
| | Renderizar | → 09 |
| | Lateral: Ferramentas | → 12 (lista fechada e versões) |
| **08 Avaliar às cegas** | Notas 0 a 10 / Marcar defeito | [ação] grava nota e marca, presas à versão que está na tela |
| | Sim, é isto / Refazer a marca / Apagar | [ação] confirma ou desfaz a marca de defeito |
| | Gravar notas do lote | [ação] só conta com as 5 notas |
| | Ver resultado da disputa | → 10 |
| | Voltar à receita | → 07 |
| **09 Exportar e fila** | Pôr na fila / Pausar | [ação] fila de um trabalho pesado por vez |
| | Ver resultado | → 10 |
| | Configurações | → 12 |
| **10 Resultado** | Abrir pasta | [ação] abre a pasta de saída do projeto |
| | Preparar aviso para o CMP | [ação] grava o texto de conteúdo alterado para o CMP (19) |
| | Refazer com ajuste | → 07 (cria versão nova; a vencedora não muda) |
| | Ver no grafo | → 11 |
| | Novo vídeo | → 01 |
| **11 Grafo** | Validar arquivo | [ação] roda validar_gep.py no vida.gep.sqlite |
| | Abrir receita / Lateral: Receitas | → 07 |
| | Voltar ao início | → 01 |
| **12 Configurações** | Salvar / Restaurar padrão | [ação] grava config.json (vale no próximo trabalho) |
| | Ajuda | → 13 |
| **13 Ajuda · modo instrução** | Próximo balão | [ação] mostra o balão seguinte (9 balões) |
| | Sair do modo instrução | → 03 |
| | Ver balões de Efeitos e cor | → 04 |

## Caminhos principais

1. **Editar vídeo existente:** 01 → 02 (conferir, origem, autorização) → 03 (cortar, juntar, transição, legenda, som) → 04 (cor, estabilizar, chave, máscara, keyframes) → 08 (nota às cegas) → 09 (fila e exportação) → 10 (resultado e o que o grafo gravou).
2. **Animar recortes (criação na versão 1):** 01 → 05 → 03 (entra como clipe com transparência) → 08 → 09 → 10.
3. **Replicar efeito de referência:** 01 → 06 (cenas e medidas) → 07 (receita, encaixes, busca de ordens) → 08 (finalistas às cegas) → 10 (disputa) → 11 (técnica com peso).
4. **Modo simples:** 01 (Fazer) → 03 (plano e tempo previsto, Rodar) → 09 → 10.

Toda tela tem saída pela fita. Nenhum botão leva a tela inexistente. Conferido por script: os 13 arquivos existem e todos os `href` apontam para eles.
