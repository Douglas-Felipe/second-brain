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

## Onde hospedar o Qwen3-Embedding-8B

Pesquisa em páginas oficiais em 26/12/2026, motivada pela [oscilação da DeepInfra](decisions/0005-answer-latency.md). Preço por milhão de tokens de entrada. Nenhum provedor novo foi testado.

| Provedor | Preço | O que diz sobre seus dados | Onde roda |
|---|---|---|---|
| DeepInfra (atual) | US$ 0,01 | não treina; apaga após um curto período | Estados Unidos |
| DeepInfra, prioridade | US$ 0,015 | igual ao atual | igual ao atual |
| Nebius | US$ 0,01 | **guarda e usa para treinar modelos auxiliares, salvo se você recusar** | região "global" |
| Fireworks | US$ 0,10 | não guarda nem registra por padrão | várias regiões; não achei como escolher no plano por uso |
| Scaleway | € 0,10 | não treina; pode guardar por tempo limitado para investigar problemas | Paris |

- **Scaleway:** o site recusou a leitura direta. Os dados vêm do resumo de busca das páginas oficiais dela e precisam ser conferidos antes de uma escolha.
- **Descartados por falta de informação clara sobre retenção:** SiliconFlow e Prime Intellect.
- **Prioridade na DeepInfra:** basta enviar `service_tier: "priority"`. A página do modelo indica suporte, mas o provedor atende no nível comum, sem erro, se ele não estiver disponível.

Fontes: [DeepInfra, modelo](https://deepinfra.com/Qwen/Qwen3-Embedding-8B), [DeepInfra, níveis](https://deepinfra.com/pricing), [DeepInfra, dados](https://docs.deepinfra.com/account/data-privacy), [Nebius, modelo](https://nebius.com/models/Qwen/Qwen3-Embedding-8B), [Nebius, termos](https://docs.tokenfactory.nebius.com/legal/terms-of-service), [Fireworks, preços](https://docs.fireworks.ai/serverless/pricing), [Fireworks, dados](https://docs.fireworks.ai/guides/security_compliance/data_handling), [Scaleway, preços](https://www.scaleway.com/en/pricing/model-as-a-service/), [Scaleway, dados](https://www.scaleway.com/en/docs/generative-apis/reference-content/data-privacy/).
