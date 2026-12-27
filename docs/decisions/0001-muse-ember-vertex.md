# 0001. Muse Ember 1.1 pelo Vertex AI

Status: **aprovado só para dados fictícios** enquanto o modelo estiver em Preview.

## Decisão

O Muse Ember 1.1 é o modelo padrão do desenvolvimento, dos evals e da demonstração, chamado pelo LangChain (`ChatOpenAI`) no endereço da Responses API do Vertex. O diário real precisa de outro modelo em `LLM_MODEL` até o Muse Ember sair de Preview.

O motivo é a seção 5(d) dos termos do Google: em ofertas Preview, nenhum termo de processamento de dados se aplica, e o cliente "should not use Pre-GA Offerings to process personal data". Um diário é feito de dados pessoais.

## Teste real em 26/12/2026

O teste de contrato (`tests/contract`) cobre texto aos poucos, contagem de tokens, uma e duas ferramentas, resposta estruturada e acentos. Na primeira execução, 5 de 6 passaram: o modelo pediu três buscas parecidas de uma vez onde o teste exigia exatamente uma. As respostas estavam certas, e o teste passou a aceitar buscas repetidas. Cada uma conta no limite de 5 buscas por pergunta.

Tempo até o primeiro texto, com 10 perguntas curtas por nível, uma de cada vez, sem ferramentas e a partir de um computador no Brasil:

| `LLM_EFFORT` | Mediana | Maior | Tokens de saída (média) |
|---|---|---|---|
| `minimal` | 0,61 s | 1,85 s | 184 |
| `low` | 0,90 s | 1,34 s | 400 |
| `medium` | 0,97 s | 1,29 s | 441 |

`low` foi o padrão até o eval medir a qualidade; a [decisão 0005](0005-answer-latency.md) o trocou por `minimal`. Uma pergunta ao diário faz pelo menos duas chamadas ao modelo e uma busca, então o tempo total será maior.

Depois do ajuste, três execuções completas deram 6/6, 6/6 e 5/6. A falha não teve a causa registrada. Ao repetir o mesmo cenário 12 vezes, 10 terminaram certas e 2 receberam erro 429, então a causa provável é o limite de uso.

**Limite de uso:** com três chamadas simultâneas, a maioria foi recusada com erro 429. Em sequência, 30 passaram em 29 s, mas o erro voltou em outra série de cerca de 30 chamadas. O valor exato da cota do projeto não foi consultado. Os evals precisam de pausa entre chamadas e novas tentativas, e a demonstração pública precisa de uma cota maior.

## Conferido na documentação em 26/12/2026

- Está em [Preview](https://docs.cloud.google.com/gemini/platform/models/partner-models/meta/muse-ember-1-1.md.txt), só no endereço `global`, sem estado guardado (`store: false`).
- `tool_choice` aceita apenas `auto`.
- O raciocínio não pode ser desligado, e o padrão é `max`.
- **Treinamento:** o Google declara não treinar com os dados do cliente sem permissão, inclusive em modelos [pre-GA](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/data-governance). Os termos da Meta dizem que ela não recebe nem treina com o conteúdo enviado por plataformas de terceiros autorizadas.
- **Compartilhamento:** o Google declara não repassar perguntas e respostas a terceiros nos [modelos de parceiros](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/partner-models/use-partner-models).
- **Preview:** sem termos de processamento de dados e sem garantia de local ([termos de serviço, seção 5](https://cloud.google.com/terms/service-terms)).
- **Sem resposta na documentação:** por quanto tempo os textos ficam guardados e se há revisão humana para abuso, no caso específico dos modelos Muse.

## Quando rever

Quando o Muse Ember sair de Preview: reler os termos e, se permitirem dados pessoais, liberar o uso no diário real.
