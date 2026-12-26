# 0004. Tamanho dos trechos

Status: **aceito**, a conferir de novo com o eval de respostas.

## Decisão

- Os trechos continuam com até 1.200 caracteres e 150 de sobreposição.
- `MIN_SIMILARITY` continua em 0: a busca não descarta resultados por nota baixa.

## Medição em 26/12/2026

Busca vetorial, Qwen3, 8 resultados e no máximo 2 trechos por anotação, no dataset fictício:

| Tamanho | Trechos | Recall@8 | Completas | Texto enviado ao modelo por busca |
|---|---|---|---|---|
| 800 | 65 | 99,4% | 23 de 24 | 1.668 caracteres |
| **1.200** | 64 | 99,4% | 23 de 24 | 1.832 caracteres |
| 2.000 | 62 | 99,4% | 23 de 24 | 1.837 caracteres |

O dataset fictício quase não diferencia os tamanhos, porque só duas anotações são longas. Um conjunto privado, com notas longas, também empatou em recall@8. Nele, o que mudou foi o volume de texto enviado ao modelo, que cresce com o tamanho do trecho.

## Motivo

- **2.000** envia mais texto, e portanto custa mais por pergunta, sem encontrar mais anotações.
- **800** envia menos texto, mas dá ao modelo pedaços menores de cada anotação longa. Só o eval de respostas mostra se isso as deixa incompletas.
- Sem diferença na busca, não há motivo para mudar o valor atual.

As notas de similaridade das anotações certas (0,43 a 0,81, sem contar perguntas de período) e das perguntas sem resposta (melhor nota de 0,47 a 0,69) se sobrepõem. Qualquer corte que barrasse as segundas também perderia anotações certas.

## Limites

- O ajuste usou as mesmas perguntas da medição, o que tende a favorecer o resultado.
- A sobreposição de 150 não foi comparada com outros valores.
