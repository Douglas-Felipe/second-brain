# 0005. Tempo de resposta

Status: **em aberto**. `minimal` foi adotado. A redução das rodadas foi medida e desfeita. O RNF02 continua sem ser cumprido.

## Medição em 26/12/2026

30 perguntas do dataset fictício, Muse Ember 1.1 em `low`, com a aplicação e o banco no mesmo computador, no Brasil. O RNF02 pede p95 de até 4 s até o início da resposta. O resultado foi 9,2 s, com 16 de 30 dentro da meta.

| Chamadas ao modelo | Perguntas | Mediana até o primeiro texto | Até 4 s |
|---|---|---|---|
| 2 | 18 | 2,4 s | 15 |
| 3 | 6 | 5,2 s | 1 |
| 4 | 6 | 6,4 s | 0 |

O tempo total se divide em modelo (59%), vetores das buscas na DeepInfra (38%) e todo o resto, com banco e aplicação (3%).

## Causas

- **Número de rodadas.** Cada rodada é uma chamada ao modelo mais as buscas que ele pede. As 6 perguntas sem resposta usam 3 ou 4 rodadas, porque o prompt manda tentar outras palavras.
- **Picos na DeepInfra.** Um vetor leva 0,4 s na mediana, mas as piores chamadas levaram 3,6 s e 4,7 s. Elas aparecem nas duas perguntas mais lentas.

## Descartado no começo

Fazer ao mesmo tempo as buscas pedidas na mesma rodada. Pelos tempos registrados, a mediana cairia de 3,8 s para 3,6 s, e só mais 2 perguntas ficariam dentro da meta. Sozinha, a mudança não compensava. Ela foi testada junto com a próxima.

## Níveis de esforço

Mesmo dia, mesmas 30 perguntas, uma rodada por nível, em sequência, já com o aviso de texto cortado corrigido:

| | `minimal` | `low` | `medium` |
|---|---|---|---|
| Afirmações sustentadas | 99,3% (136 de 137) | 100% (117) | 100% (127) |
| Pontos esperados | 98,2% | 98,2% | 96,5% |
| Recusas corretas | 6 de 6 | 6 de 6 | 6 de 6 |
| Mediana até o primeiro texto | 3,0 s | 3,4 s | 4,1 s |
| Até 4 s | 21 de 30 | 17 de 30 | 13 de 30 |
| p95 | 6,3 s | 8,2 s | 7,4 s |
| Chamadas ao modelo | 70 | 85 | 81 |
| Custo médio por pergunta | US$ 0,00041 | US$ 0,00057 | US$ 0,00066 |

Os três passam nas metas de qualidade, com diferenças de um ou dois itens, pequenas demais para separar os níveis em uma rodada. As notas são do avaliador automático. Em 20 respostas da rodada anterior, com `low`, ele concordou com uma pessoa em 87,5% das notas (35 de 40). O avaliador só reprovou 2 dessas respostas, e a pessoa aprovou as duas; a amostra não mostra se ele percebe erros de verdade. A única afirmação reprovada no `minimal` foi um exagero: "deu trabalho" virou "o mais trabalhoso".

Nenhum nível cumpre o RNF02. O `minimal` é o mais rápido e o mais barato, e passou a ser o padrão.

## Testado e desfeito: menos rodadas

No `minimal`, as 6 perguntas sem resposta seguiam o mesmo roteiro: uma busca, depois duas ou três com outras palavras, e só então a recusa. O teste (commit `9a6a869`) pedia 2 ou 3 buscas já na primeira rodada, feitas ao mesmo tempo.

| `minimal`, uma rodada cada | Antes | Com menos rodadas |
|---|---|---|
| Afirmações sustentadas | 99,3% | 100% |
| Pontos esperados | 98,2% | 96,5% |
| Recusas corretas | 6 de 6 | 6 de 6 |
| Mediana até o primeiro texto | 3,0 s | 5,1 s |
| Até 4 s | 21 de 30 | 12 de 30 |
| Tempo do modelo por pergunta | 2,0 s | 1,9 s |
| Mediana de um vetor na DeepInfra | 0,4 s | 2,1 s |
| Pior vetor | 3,2 s | 20,1 s |

A regra combinada antes da medição era manter a mudança só se o tempo melhorasse. Ele piorou, então ela saiu.

A comparação não é limpa. Quase toda a piora veio da DeepInfra, e o teste abaixo indica um período ruim do provedor, não o efeito das buscas simultâneas. O que ela mostra com segurança é que o ganho no modelo é pequeno: 0,1 s por pergunta.

## DeepInfra: isoladas ou simultâneas

60 buscas fictícias em 26/12/2026, à noite, em 15 ciclos. Cada ciclo fez uma busca isolada e três simultâneas, em ordem sorteada e com conexão nova.

| | Isolada (15) | Simultânea (45) |
|---|---|---|
| Mediana | 1,1 s | 1,2 s |
| Acima de 2 s | 3 (20%) | 8 (18%) |
| Pior | 6,8 s | 5,8 s |
| Só abrir a conexão, mediana | 0,36 s | 0,36 s |

- Fazer buscas ao mesmo tempo não atrasa. O provedor é que oscila: a espera pela resposta foi de 0,3 s a 6,4 s com textos do mesmo tamanho.
- Abrir a conexão custa 0,36 s. O cliente HTTP a fecha após 5 s parada, então quase toda pergunta paga esse tempo.

É uma noite só, a partir de um computador no Brasil.

Dois ajustes saíram daqui:

- A conexão fica aberta por até 5 minutos sem uso, em vez de 5 segundos.
- A busca espera no máximo 5 s pelo vetor, em vez de 20 s. Depois disso, a busca por palavras responde, com aviso de resultado parcial. Neste teste, seriam 3 de 60 buscas. A reserva encontra menos anotações, como mostra a [decisão 0003](0003-vector-search.md).

## DeepInfra: nível de prioridade

Mais 60 buscas fictícias na mesma noite, em 30 pares com ordem sorteada, na mesma conexão. A primeira busca, que abriu a conexão, ficou fora da tabela.

| | Comum (30) | Prioridade (29) |
|---|---|---|
| Mediana | 0,24 s | 0,24 s |
| Acima de 2 s | 3 | 1 |
| Pior | 4,2 s | 4,7 s |

- A prioridade não muda o tempo típico e não elimina os picos. Três contra um é pouco para dizer que ela os reduz, e a resposta não informa o nível usado. Ela continua desligada.
- A DeepInfra manteve a conexão aberta depois de pausas de 15 e 30 s. Pausas maiores não foram testadas.

## A medir

- Se os picos continuarem incomodando, [outro provedor do mesmo modelo](../model-prices.md#onde-hospedar-o-qwen3-embedding-8b).
- O tempo na AWS, onde a distância até os provedores é outra.
