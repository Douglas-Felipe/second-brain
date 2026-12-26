# 0005. Tempo de resposta

Status: **em aberto**. Este texto registra a causa; a correção depende de novas medições.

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

## Descartado

Fazer ao mesmo tempo as buscas pedidas na mesma rodada. Pelos tempos registrados, a mediana cairia de 3,8 s para 3,6 s, e só mais 2 perguntas ficariam dentro da meta. Não compensa a complexidade agora.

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

Os três passam nas metas de qualidade, com diferenças de um ou dois itens, pequenas demais para separar os níveis em uma rodada. As notas são do avaliador automático e ainda não foram conferidas por uma pessoa. A única afirmação reprovada no `minimal` foi um exagero: "deu trabalho" virou "o mais trabalhoso".

Nenhum nível cumpre o RNF02. O `minimal` é o mais rápido e o mais barato; o padrão continua `low` até a escolha ser aprovada.

## A medir

- Uma rodada a menos quando a primeira busca não encontra nada útil, sem piorar as recusas.
- O tempo na AWS, onde a distância até os provedores é outra.
