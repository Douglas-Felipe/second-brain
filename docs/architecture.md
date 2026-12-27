# Arquitetura do segundo cérebro

> Arquitetura da etapa 1 (diário por texto). O código roda no computador e, desde 27/12/2026, na AWS, no ambiente de demonstração. O que é de etapas futuras está identificado.

Os motivos das escolhas estão no [documento de requisitos](superpowers/specs/2026-12-26-second-brain-design.md). As tarefas estão no [plano da etapa 1](superpowers/plans/2026-12-26-stage-1-text-diary.md).

## Visão geral

A aplicação é uma só, em uma imagem Docker que roda em dois papéis: `api` atende o navegador, e `worker` processa as anotações. O Postgres guarda textos, vetores, índice textual e custos.

```mermaid
flowchart TB
    user(["Navegador<br/>React"])

    subgraph aws["AWS"]
        api["Lambda api<br/>FastAPI e interface"]
        queue[["Fila SQS"]]
        dlq[["Fila de falhas"]]
        worker["Lambda worker<br/>mesma imagem Docker"]
        schedule["Agendamentos<br/>varredura diária, cópia semanal"]
        s3[("S3<br/>cópias de segurança")]
    end

    db[("Postgres na Neon<br/>textos, vetores, custos")]

    subgraph ai["APIs de IA"]
        llm["Muse Ember 1.1<br/>Vertex AI"]
        emb["Qwen3-Embedding-8B<br/>DeepInfra"]
    end

    grafana["Grafana Cloud<br/>Tempo, Loki, painéis"]

    user -->|HTTPS| api
    api --> db
    api -->|id da entrada| queue
    queue --> worker
    queue -.->|após 5 recebimentos| dlq
    schedule --> worker
    worker --> db
    worker --> s3
    api -->|pergunta e trechos| llm
    api -->|vetor da pergunta| emb
    worker -->|vetores dos trechos| emb
    api -.->|rastros e logs, sem texto do diário| grafana
    worker -.->|rastros e logs, sem texto do diário| grafana
    grafana -.->|lê custos e estados| db
```

O modelo de resposta troca por configuração (`LLM_MODEL`) entre Muse Ember, Claude, GPT e Gemini.

## Organização do código

Back e front seguem as mesmas quatro camadas. As setas mostram quem pode importar quem: tudo aponta para o domínio, que não conhece banco, web nem provedores de IA.

```mermaid
flowchart LR
    root["Composição<br/>bootstrap.py, main.py"] --> pres["Apresentação<br/>rotas HTTP, linha de comando"]
    root --> infra["Infraestrutura<br/>Postgres, IA, filas, cópias"]
    pres --> app["Aplicação<br/>casos de uso e portas"]
    infra -->|implementa as portas| app
    app --> domain["Domínio<br/>regras puras"]
    pres --> domain
    infra --> domain
```

**Back (`backend/src/second_brain/`)**

| Pasta | O que fica aqui |
|---|---|
| `domain/` | estados da anotação, divisão em trechos, citações, junção da busca, preços e limite |
| `application/` | guardar, processar, buscar, perguntar, medir, exportar; `ports.py` define o que cada caso de uso precisa do mundo externo |
| `infrastructure/` | repositórios SQL, provedores de IA, filas, destino das cópias, senha |
| `presentation/` | rotas por assunto, tradução de erros, envio aos poucos, linha de comando |
| `shared/` | configuração e telemetria, usadas por todas as camadas menos o domínio |

`bootstrap.py` escolhe as peças reais e `main.py` tem os pontos de entrada. Só eles conhecem todas as camadas.

A camada de aplicação usa o `langchain-core` diretamente: ele já é a abstração que permite trocar de modelo, e outra por cima só repetiria a primeira.

**Front (`frontend/src/`)**

| Pasta | O que fica aqui |
|---|---|
| `domain/` | tipos e regras puras: anotação, conversa, gasto, datas |
| `infrastructure/` | chamadas HTTP e leitura da resposta aos poucos |
| `application/` | hooks com o estado e as ações: sessão, anotações, conversa |
| `presentation/` | páginas, componentes e estilos, sem chamadas ao servidor |

No front, a aplicação importa a infraestrutura diretamente, porque só existe um servidor com quem falar.

**Onde mexer**

| Para | Mude |
|---|---|
| usar outro provedor de embeddings compatível | uma entrada em `infrastructure/ai/embeddings.py` e outra em `shared/config.py` |
| guardar cópias em outro lugar | uma classe em `infrastructure/backup_storage.py` |
| responder a um erro novo com uma mensagem própria | uma linha em `presentation/http/errors.py` |

Um import na direção errada quebra a verificação: `backend/tests/test_architecture.py` no back e o eslint no front.

## Guardar uma anotação

O texto é salvo antes de qualquer chamada de IA. Se a fila ou os provedores falharem, a anotação continua no banco.

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as api
    participant P as Postgres
    participant Q as Fila
    participant W as worker
    participant E as Embeddings

    U->>A: Guardar
    A->>P: salva o texto como pendente
    A->>Q: envia o id
    A-->>U: anotação guardada
    Q->>W: entrega o id
    W->>P: lê texto e versão, marca processando
    W->>P: confere o limite de gastos
    W->>E: envia os trechos
    E-->>W: vetores
    W->>P: registra o custo
    alt versão não mudou
        W->>P: troca os trechos e marca pronta
    else editada ou excluída no meio
        W->>W: descarta o resultado
    end
```

### Estados de uma anotação

```mermaid
stateDiagram-v2
    [*] --> pendente: Guardar
    pendente --> processando: worker pega a entrada
    processando --> pronta: trechos salvos
    processando --> pendente: falha temporária
    processando --> pendente: limite de gastos atingido
    processando --> falhou: 3ª falha
    falhou --> pendente: Tentar de novo
    pronta --> pendente: Editar
```

Atingir o limite de gastos não conta como tentativa. A varredura reenvia as entradas pendentes quando houver cota.

## Perguntar ao diário

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as api
    participant M as Modelo
    participant E as Embeddings
    participant P as Postgres

    U->>A: Perguntar
    loop até 5 buscas
        A->>P: confere o limite de gastos
        A->>M: pergunta, conversa e ferramentas
        M-->>A: pede uma busca
        A->>E: vetor da pergunta
        A->>P: busca por significado
        P-->>A: trechos com data
    end
    A->>M: trechos encontrados
    M-->>A: resposta com citações
    A->>A: remove citações que não vieram da busca
    A-->>U: texto aos poucos, com fontes
    A->>P: salva conversa, custo e tempo
```

As ferramentas do modelo apenas leem. Um texto malicioso em uma anotação não consegue alterar nem apagar o diário.

### Busca

```mermaid
flowchart LR
    q["Pergunta"] --> v["Busca vetorial<br/>por significado"]
    v -->|encontrou| top["8 melhores trechos<br/>no máximo 2 por anotação"]
    v -->|sem vetores| t["Busca textual<br/>por palavra, sem acentos"]
    t --> top
```

Se os embeddings falharem, a busca textual assume, e a interface avisa que o resultado é parcial. A híbrida, que junta as duas por posição (RRF), continua no código só para comparação nos evals. O motivo está na [decisão 0003](decisions/0003-vector-search.md).

## Dados

```mermaid
erDiagram
    entries ||--o{ chunks : "dividida em"
    conversations ||--o{ messages : "contém"
    messages }o..o{ entries : "cita"

    entries {
        bigint id PK
        text text "original, literal"
        date entry_date
        text status
        int attempts
        int version
    }
    chunks {
        bigint id PK
        bigint entry_id FK
        int ordinal
        text text
        vector embedding "1024 dimensões"
        text embedding_model
        tsvector search
    }
    conversations {
        uuid id PK
        timestamptz created_at
    }
    messages {
        bigint id PK
        uuid conversation_id FK
        text role
        text text
        bigint_array source_entry_ids
        int first_token_ms
        text trace_id
    }
    llm_usage {
        bigint id PK
        text operation
        text model
        int input_tokens
        int output_tokens
        numeric cost_usd "nulo se desconhecido"
        numeric budget_usd
        int duration_ms
        text outcome
        text trace_id
    }
```

As tabelas auxiliares `login_attempts` e `demo_questions` ficaram de fora do diagrama. A etapa 2 acrescenta temas e conexões. A etapa 3 acrescenta anexos.

## Ambientes

| Parte | No computador (`docker compose up`) | Na AWS |
|---|---|---|
| Aplicação | um contêiner | Lambdas `api` e `worker` |
| Fila | thread no próprio processo | SQS |
| Banco | Postgres com pgvector | Neon |
| Cópias | pasta local | S3 |
| Observabilidade | `grafana/otel-lgtm` | Grafana Cloud |

Na AWS há duas instalações separadas, com banco, chaves e limite de gastos próprios:

- **`diary`:** o diário real, com login.
- **`demo`:** pública, somente leitura, com anotações que explicam o próprio projeto (`demo/projeto.md`), carregadas a cada publicação.

## Publicação e segredos

```mermaid
flowchart LR
    pr["Pull request"] --> ci["CI<br/>testes, eval de busca, varredura de segredos"]
    ci --> main["main"]
    main --> ok{"Aprovação manual"}
    ok --> deploy["Deploy<br/>imagem, migrações, Lambdas"]
    secrets["GitHub Secrets<br/>um conjunto por ambiente"] --> deploy
    deploy -->|OIDC, sem chave fixa| cloud["AWS"]
    cloud -->|credencial temporária| google["Vertex AI"]
```

O repositório contém apenas `.env.example`, sem valores reais. O Lambda acessa o Google com credencial temporária ([decisão 0006](decisions/0006-aws-lambda.md)).

## O que sai do seu controle

| Destino | O que recebe |
|---|---|
| Neon | todo o conteúdo do diário |
| S3 | cópias semanais das anotações |
| DeepInfra | trechos das anotações e perguntas |
| Vertex AI | perguntas, conversa atual e trechos encontrados |
| Grafana Cloud | tempos, custos, estados e erros, sem texto do diário |
