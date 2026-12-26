# Preços dos modelos de IA

Conferidos em 26/12/2026 nas páginas oficiais, em dólares por milhão de tokens. Os valores usados pela aplicação ficam em [prices.toml](../backend/src/second_brain/infrastructure/ai/prices.toml).

| Modelo | Chave | Entrada | Saída | Avaliar 30 respostas | Responder 150 perguntas |
|---|---|---|---|---|---|
| Muse Ember 1.1 | login do Google Cloud | 0,07 | 0,35 | não se avalia | 0,17 |
| Claude Haiku 5.5 | `ANTHROPIC_API_KEY` | 0,10 | 0,50 | 0,05 | 0,25 |
| Claude Sonnet 5.6 | `ANTHROPIC_API_KEY` | 2,00 | 10,00 | 0,90 | 4,95 |
| GPT-6 Luna | `OPENAI_API_KEY` | 0,10 | 0,50 | 0,05 | 0,25 |
| GPT-6.1 Terra | `OPENAI_API_KEY` | 1,00 | 5,00 | 0,45 | 2,48 |
| GPT-6.2 Sol | `OPENAI_API_KEY` | 2,00 | 10,00 | 0,90 | 4,95 |
| Gemini 3.5 Flash-Lite | `GOOGLE_API_KEY` | 0,30 | 2,50 | 0,20 | 0,97 |
| Gemini 4 Hydrogen | `GOOGLE_API_KEY` | 1,50 | 7,50 | 0,68 | 3,71 |

As duas últimas colunas são estimativas: 5 mil tokens de entrada e 2 mil de saída por avaliação, e 9 mil e 1.500 por pergunta respondida. Cada modelo gasta uma quantidade diferente de tokens, então o custo real sai só na medição.

## Uso dos dados

- **Anthropic e OpenAI:** não treinam com os dados da API sem autorização. A retenção padrão é de até 30 dias.
- **Gemini:** no plano pago, o Google não usa os dados para melhorar os produtos. **No plano gratuito, usa**, então ele não serve para o diário real.

Fontes: [Claude](https://platform.claude.com/docs/en/about-claude/pricing), [OpenAI](https://developers.openai.com/api/docs/pricing), [Gemini](https://ai.google.dev/gemini-api/docs/pricing), [Muse Ember](https://cloud.google.com/model-garden/partner-models/pricing), [dados na Anthropic](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), [dados na OpenAI](https://developers.openai.com/api/docs/guides/your-data).
