# Segundo cérebro

Português | [English](README.en.md)

Um diário pessoal com inteligência artificial. Você anota o que fez e estudou, depois pergunta em linguagem comum. O sistema procura nas anotações e responde citando de quais delas tirou cada informação. Quando não encontra, diz que não encontrou.

**[Abrir a demonstração](https://ubavxqf6byctfsheuxwtw5lnea0pjcuy.lambda-url.us-east-1.on.aws/)**: o diário de lá explica o próprio projeto. Pergunte "Por que Postgres?" ou "Como funciona a busca?". São 5 perguntas por dia por visitante, e a primeira visita pode demorar alguns segundos.

![Demonstração, com o campo de pergunta e a lista de anotações sobre o projeto](docs/images/demo.png)

## O que já funciona

- Guardar, editar, excluir e filtrar anotações por data. O texto é salvo antes de qualquer chamada de IA.
- Perguntar e receber a resposta aos poucos, com links para as anotações usadas.
- Busca por significado, com busca por palavras de reserva se o provedor de vetores falhar.
- Troca do modelo de resposta por configuração: Muse Ember, Claude, GPT ou Gemini.
- Custo de cada chamada registrado, com limite mensal de gastos.
- Exportar, importar e copiar os dados.

Ainda não existem: temas e mapa de conexões, áudio, imagem e assistente por voz. Eles estão nas [próximas etapas](docs/superpowers/specs/2026-12-26-second-brain-design.md#2-etapas).

## Como funciona

```mermaid
flowchart LR
    user(["Navegador<br/>React"]) --> api["api<br/>FastAPI"]
    api --> db[("Postgres + pgvector")]
    api --> queue[["Fila"]] --> worker["worker"]
    worker --> db
    worker -->|gera vetores| emb["Qwen3-Embedding-8B"]
    api -->|vetor da pergunta| emb
    api -->|pergunta e anotações| llm["Modelo de resposta"]
```

O modelo recebe a pergunta e duas ferramentas de leitura: buscar por assunto e listar por período. Ele escreve a resposta com o que encontrou, e o sistema descarta citações de anotações que não foram consultadas.

| Parte | Tecnologia |
|---|---|
| Servidor | Python 3.13, FastAPI, SQLAlchemy, LangChain |
| Interface | TypeScript, React, Vite |
| Dados | PostgreSQL com pgvector |
| Nuvem | AWS Lambda, SQS, S3 e EventBridge; banco na Neon; Terraform |
| Observabilidade | OpenTelemetry, Grafana, Loki e Tempo no ambiente local; Grafana Cloud na versão publicada |
| Qualidade | pytest, Playwright, ruff, mypy, eslint, gitleaks, GitHub Actions |

Mais detalhes na [arquitetura](docs/architecture.md). Os motivos de cada escolha estão nas [decisões técnicas](docs/decisions/).

## Resultados

Medidos em 26/12/2026 com 62 anotações fictícias e 30 perguntas, 6 delas sem resposta no diário. Quem respondeu foi o Muse Ember 1.1, e quem avaliou foi o Claude Sonnet 5.6.

| Medida | Resultado | Meta |
|---|---|---|
| Anotações certas entre os 8 primeiros resultados da busca | 99,4% | 85% |
| Afirmações sustentadas pelas anotações citadas | 99,3% | 90% |
| Perguntas sem resposta recusadas | 6 de 6 | 5 de 6 |
| Respostas que começam em até 4 s | **21 de 30** | 95% |

- **A meta de tempo não foi cumprida.** As causas e o que já foi tentado estão na [decisão 0005](docs/decisions/0005-answer-latency.md).
- **O conjunto é pequeno e fictício.** Um diário real, com textos longos, pode ter resultado pior.
- **O avaliador automático** concordou com uma pessoa em 87,5% das notas, em 20 respostas.

Cada pergunta à demonstração gera um rastro com o tempo de cada passo. Este é o painel de desempenho no Grafana Cloud, com as 6 primeiras perguntas registradas nele:

![Painel de desempenho no Grafana, com os tempos de resposta, o tempo de cada passo e as perguntas mais lentas](docs/images/grafana.png)

## Custos

| Item | Valor |
|---|---|
| Uma pergunta com o Muse Ember | cerca de US$ 0,0004, medido |
| Infraestrutura da demonstração | menos de US$ 0,50 por mês, estimado |

O valor muda com o modelo escolhido. Veja a [comparação de preços](docs/model-prices.md).

## Rodar no seu computador

Você precisa de Docker, de uma chave da [DeepInfra](https://deepinfra.com/dash/api_keys), para a busca, e de uma chave do provedor que vai responder. O exemplo usa a [Anthropic](https://platform.claude.com).

1. Baixe o projeto e crie o arquivo de configuração:

   ```sh
   git clone https://github.com/Douglas-Felipe/second-brain.git
   cd second-brain
   cp .env.example .env
   ```

2. No `.env`, preencha:

   ```sh
   LLM_MODEL=anthropic:claude-haiku-5-5
   ANTHROPIC_API_KEY=sua-chave
   DEEPINFRA_API_KEY=sua-chave
   MONTHLY_AI_LIMIT_USD=5
   SESSION_SECRET=um-texto-aleatório-com-pelo-menos-32-caracteres
   ```

3. Gere o hash da sua senha:

   ```sh
   docker compose run --rm --build app second-brain hash-password
   ```

   Copie a linha `APP_PASSWORD_HASH=...` que ele mostra para o `.env`, no lugar da que está vazia.

4. Inicie:

   ```sh
   docker compose up --build
   ```

O diário abre em <http://localhost:8000>, e o Grafana, em <http://localhost:3000>. Todas as variáveis estão explicadas no [.env.example](.env.example).

Para usar o Muse Ember no Docker, preencha também `GOOGLE_CLOUD_PROJECT` e `GOOGLE_CREDENTIALS_JSON`. Ele está em Preview, e os termos do Google pedem para não usá-lo com dados pessoais ([decisão 0001](docs/decisions/0001-muse-ember-vertex.md)).

Para publicar na AWS, siga o [guia de infraestrutura](infra/README.md).

## Desenvolver

Com [uv](https://docs.astral.sh/uv/), Node.js e o banco local (`docker compose up -d db`):

```sh
uv sync --project backend
cd backend && uv run pytest
```

```sh
cd frontend && npm ci && npm run build
npx playwright install chromium && npm run e2e
```

```sh
uv run --project backend python -m evals.retrieval
```

Os testes usam modelos falsos, e a medição da busca lê vetores já salvos. Nenhum dos três gasta com IA.

## Limites

- Atende uma única pessoa, sem cadastro nem compartilhamento.
- Trechos das anotações passam pelos provedores de IA que você configurar. Leia os termos de cada um.
- Com o provedor de vetores fora do ar, a busca por palavras encontrou só 65,1% das anotações certas na medição.

## Licença

[MIT](LICENSE).
