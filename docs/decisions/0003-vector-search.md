# 0003. Busca por significado como principal

Status: **aceito**. Substitui a escolha da busca híbrida na [decisão 0002](0002-embeddings.md).

## Decisão

- O diário usa a busca vetorial. A textual é a reserva: entra quando o provedor de embeddings falha ou quando nenhum trecho tem vetor do modelo atual, como logo depois de trocar de modelo.
- Cada anotação ocupa no máximo 2 dos 8 resultados.
- A híbrida continua no código só para ser comparada pelo `evals.retrieval`.

## Motivo

A híbrida ficou atrás da vetorial no dataset fictício e, com diferença maior, em um segundo conjunto, privado, feito com notas de estudo reais. Os números do conjunto privado não são publicados.

O conjunto privado também mostrou um problema que o fictício escondia: notas longas viram vários trechos, e uma só ocupava quase todo o resultado. O limite de 2 abre espaço para outras notas sem deixar o modelo com um único pedaço de uma nota longa.

## Medição em 26/12/2026, dataset fictício, Qwen3

| Busca | Recall@8 | Completas |
|---|---|---|
| **Vetorial (principal)** | 99,4% | 23 de 24 |
| Híbrida | 98,6% | 23 de 24 |
| Textual (reserva) | 65,1% | 14 de 24 |

## Limites

- Com o provedor fora do ar, a qualidade cai para a da textual, e a interface avisa que o resultado é parcial.
- O limite de 2 foi escolhido nas mesmas perguntas da medição, o que tende a favorecer o resultado.
- Se aparecerem códigos ou nomes que a vetorial não encontra, eles entram no dataset, e a híbrida volta a ser avaliada.
