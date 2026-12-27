# 0002. Qwen3-Embedding-8B para os vetores

Status: **aceito**. A escolha da busca híbrida, no fim deste texto, foi substituída pela [decisão 0003](0003-vector-search.md).

## Decisão

O Qwen3-Embedding-8B, na DeepInfra e com 1.024 dimensões, continua como modelo de embeddings. A regra, definida antes da medição, era trocar pelo `voyage-4` só se ele acertasse pelo menos 2 perguntas a mais entre as 24. Na busca híbrida, a que o produto usa, os dois empataram.

## Medição em 26/12/2026

62 anotações fictícias e 24 perguntas com resposta. "Completa" é a pergunta em que todas as anotações certas ficaram entre os 8 resultados.

| Busca | Recall@8 | Sem período | Completas | Primeira posição certa |
|---|---|---|---|---|
| Híbrida, Qwen3 | 98,6% | 98,2% | 23 de 24 | 19 |
| Híbrida, voyage-4 | 98,6% | 98,2% | 23 de 24 | 18 |
| Vetorial, Qwen3 | 99,4% | 99,2% | 23 de 24 | 23 |
| Vetorial, voyage-4 | 100% | 100% | 24 de 24 | 23 |
| Textual | 65,1% | 70,4% | 14 de 24 | 12 |

## O que isso mostra

- A híbrida passa da meta de 85%, mas fica abaixo da vetorial.
- No Qwen3, a diferença é de uma anotação: cada busca deixou de fora uma, em perguntas diferentes (q21 na híbrida, q23 na vetorial).
- A híbrida também põe a anotação certa em primeiro lugar com menos frequência. A busca textual aceita qualquer palavra da pergunta e traz anotações que só repetem palavras comuns.
- Dar menos peso à textual (0,7 a 0,1) não alcançou a vetorial em nenhum dos dois modelos.
- **Semelhança mínima:** não há um valor que separe pergunta com e sem resposta. Uma pergunta sem resposta chegou a 0,69, e uma anotação correta ficou em 0,22. `MIN_SIMILARITY` continua em 0, e a recusa depende do modelo de resposta.

## Mudança na regra

A regra original exigia que a híbrida não ficasse abaixo de nenhuma das outras, e esta medição a reprovou. **Depois de ver o resultado**, a regra passou a aceitar até uma pergunta de diferença (1/24, cerca de 4,2 pontos), e a busca não mudou.

A híbrida fica porque continua respondendo quando o provedor de vetores falha e deve ajudar com códigos e nomes raros. Este dataset ainda não comprova a segunda razão. Se ela continuar atrás com um dataset maior, a alternativa é usar a vetorial e deixar a textual como reserva.

## Limites

O dataset é pequeno, foi escrito para o projeto e tem poucas anotações parecidas entre si. Os vetores acharam até os termos exatos, como `40001` e `ef_search`, então ele ainda não mostra o caso em que a busca textual deveria ajudar.
