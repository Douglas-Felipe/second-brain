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

## A medir

- `minimal` no lugar de `low`: no teste da [decisão 0001](0001-muse-ember-vertex.md), ele começou a escrever 0,3 s antes em cada chamada. Falta saber se a qualidade se mantém.
- Uma rodada a menos quando a primeira busca não encontra nada útil, sem piorar as recusas.
- O tempo na AWS, onde a distância até os provedores é outra.
