# Second Brain

[Português](README.md) | English

A personal diary with AI. You write down what you did and studied, then ask questions in plain language. The system searches your notes and answers, citing the notes behind each statement. When it finds nothing, it says so.

**[Open the demo](https://ubavxqf6byctfsheuxwtw5lnea0pjcuy.lambda-url.us-east-1.on.aws/)**: its diary explains the project itself. The interface, the notes and the answers are in Portuguese. Try "Por que Postgres?" (why Postgres?) or "Como funciona a busca?" (how does search work?). Each visitor gets 5 questions a day, and the first visit may take a few seconds.

![Demo page with the question field and the list of notes about the project](docs/images/demo.png)

## What works today

- Save, edit, delete and filter notes by date. The text is stored before any AI call.
- Ask questions and get a streamed answer with links to the notes it used.
- Semantic search, with keyword search as a fallback if the embedding provider fails.
- Switch the answering model through configuration: Muse Ember, Claude, GPT or Gemini.
- Cost recorded for every call, with a monthly spending limit.
- Export, import and back up your data.

Not built yet: topics and a connection map, audio, images and a voice assistant. They are in the [next stages](docs/superpowers/specs/2026-12-26-second-brain-design.md#2-etapas) (in Portuguese).

## How it works

```mermaid
flowchart LR
    user(["Browser<br/>React"]) --> api["api<br/>FastAPI"]
    api --> db[("Postgres + pgvector")]
    api --> queue[["Queue"]] --> worker["worker"]
    worker --> db
    worker -->|creates embeddings| emb["Qwen3-Embedding-8B"]
    api -->|question embedding| emb
    api -->|question and notes| llm["Answering model"]
```

The model receives the question and two read-only tools: search by subject and list by period. It writes the answer from what it found, and the system drops citations to notes that were never retrieved.

| Part | Technology |
|---|---|
| Server | Python 3.13, FastAPI, SQLAlchemy, LangChain |
| Interface | TypeScript, React, Vite |
| Data | PostgreSQL with pgvector |
| Cloud | AWS Lambda, SQS, S3 and EventBridge; database on Neon; Terraform |
| Observability | OpenTelemetry, Grafana, Loki and Tempo locally; Grafana Cloud for the deployed version |
| Quality | pytest, Playwright, ruff, mypy, eslint, gitleaks, GitHub Actions |

See the [architecture](docs/architecture.md) for details and the [decision records](docs/decisions/) for the reasons behind each choice. Both are in Portuguese.

## Results

Measured on December 26, 2026 with 62 fictional notes and 30 questions, 6 of which have no answer in the diary. Muse Ember 1.1 answered, and Claude Sonnet 5.6 graded.

| Measure | Result | Goal |
|---|---|---|
| Correct notes among the top 8 search results | 99.4% | 85% |
| Statements supported by the cited notes | 99.3% | 90% |
| Unanswerable questions declined | 6 of 6 | 5 of 6 |
| Answers that start within 4 s | **21 of 30** | 95% |

- **The latency goal has not been met.** [Decision 0005](docs/decisions/0005-answer-latency.md) covers the causes and what was tried.
- **The dataset is small and fictional.** A real diary with long notes may score lower.
- **The automatic grader** agreed with a person on 87.5% of the grades, across 20 answers.

Every question to the demo produces a trace with the time each step took. This is the performance dashboard in Grafana Cloud, with the first 6 questions it recorded:

![Grafana performance dashboard with response times, the time of each step and the slowest questions](docs/images/grafana.png)

## Costs

| Item | Amount |
|---|---|
| One question with Muse Ember | about US$0.0004, measured |
| Demo infrastructure | under US$0.50 a month, estimated |

Costs depend on the model you choose. See the [price comparison](docs/model-prices.md).

## Run it locally

You need Docker, a [DeepInfra](https://deepinfra.com/dash/api_keys) key for search, and a key from the provider that will answer. This example uses [Anthropic](https://platform.claude.com).

1. Get the project and create the configuration file:

   ```sh
   git clone https://github.com/Douglas-Felipe/second-brain.git
   cd second-brain
   cp .env.example .env
   ```

2. Fill in these values in `.env`:

   ```sh
   LLM_MODEL=anthropic:claude-haiku-5-5
   ANTHROPIC_API_KEY=your-key
   DEEPINFRA_API_KEY=your-key
   MONTHLY_AI_LIMIT_USD=5
   SESSION_SECRET=random-text-with-at-least-32-characters
   ```

3. Generate your password hash:

   ```sh
   docker compose run --rm --build app second-brain hash-password
   ```

   Copy the `APP_PASSWORD_HASH=...` line it prints into `.env`, replacing the empty one.

4. Start it:

   ```sh
   docker compose up --build
   ```

The diary opens at <http://localhost:8000> and Grafana at <http://localhost:3000>. Every variable is explained in [.env.example](.env.example) (in Portuguese).

To use Muse Ember in Docker, also set `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CREDENTIALS_JSON`. It is in Preview, and Google's terms ask you not to use it with personal data ([decision 0001](docs/decisions/0001-muse-ember-vertex.md)).

To deploy to AWS, follow the [infrastructure guide](infra/README.md) (in Portuguese).

## Development

With [uv](https://docs.astral.sh/uv/), Node.js and the local database (`docker compose up -d db`):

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

Tests use fake models, and the search eval reads saved embeddings. None of the three spends money on AI.

## Limitations

- It serves a single person, with no sign-up or sharing.
- Excerpts from your notes go through the AI providers you configure. Read their terms.
- With the embedding provider down, keyword search found only 65.1% of the correct notes in the eval.

## License

[MIT](LICENSE).
