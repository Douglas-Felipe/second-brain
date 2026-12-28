# Onde pegar cada segredo e variável

Tudo fica em [Settings → Environments](https://github.com/Douglas-Felipe/second-brain/settings/environments), dentro do ambiente `demo` ou `diary`. Nada vai nos segredos gerais do repositório, porque os dois ambientes usam os mesmos nomes com valores diferentes.

- **Segredo:** em *Environment secrets*. O GitHub esconde o valor nos registros.
- **Variável:** em *Environment variables*. O valor pode aparecer nos registros, que são públicos.

Cole os valores sem aspas. Nunca os coloque em conversas, issues ou arquivos do Git.

## Resumo

| Nome | Tipo | `demo` | `diary` | De onde vem |
|---|---|---|---|---|
| `DATABASE_URL` | segredo | sim | sim, outro banco | [Neon](#neon) |
| `AWS_DEPLOY_ROLE` | segredo | sim | sim, outro papel | [Terraform](#aws) |
| `STATE_BUCKET` | segredo | sim | sim, igual | [Terraform](#aws) |
| `ALERT_EMAIL` | segredo | sim | sim | o e-mail que recebe os avisos de falha |
| `SESSION_SECRET` | segredo | sim | sim, outro valor | [gerado por você](#gerados-por-você) |
| `APP_PASSWORD_HASH` | segredo | não | sim | [gerado por você](#gerados-por-você) |
| `DEEPINFRA_API_KEY` | segredo | sim | sim | [DeepInfra](#chaves-de-ia) |
| `GOOGLE_CLOUD_PROJECT` | segredo | com Muse Ember | não | [Google Cloud](#google-cloud) |
| `GOOGLE_CREDENTIALS_JSON` | segredo | com Muse Ember | não | [Google Cloud](#google-cloud) |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` ou `GOOGLE_API_KEY` | segredo | não | uma, a do modelo escolhido | [chaves de IA](#chaves-de-ia) |
| `OTEL_EXPORTER_OTLP_HEADERS` | segredo | opcional | opcional | [Grafana Cloud](#grafana-cloud) |
| `LLM_MODEL` | variável | sim | sim | [valores](#variáveis) |
| `MONTHLY_AI_LIMIT_USD` | variável | sim | sim | [valores](#variáveis) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | variável | opcional | opcional | [Grafana Cloud](#grafana-cloud) |
| `LLM_EFFORT`, `EMBEDDING_MODEL`, `DEMO_DAILY_PER_VISITOR`, `DEMO_DAILY_TOTAL` | variável | opcional | opcional | já têm valor padrão |

`VOYAGE_API_KEY` só é necessária se `EMBEDDING_MODEL` usar a Voyage. `DEMO_MODE`, `QUEUE_URL` e `BACKUP_DESTINATION` são preenchidas pelo próprio deploy.

## Neon

Em [console.neon.tech](https://console.neon.tech), abra o projeto do ambiente, clique em **Connect**, desligue **Connection pooling** e copie o endereço que começa com `postgresql://`. Use um projeto por ambiente, em `aws-us-east-1`.

## AWS

Saem da base da conta, aplicada no [passo 1](README.md#1-base-da-conta). Dentro de `infra/bootstrap`:

```powershell
terraform output
```

- `state_bucket` é o valor de `STATE_BUCKET`, nos dois ambientes.
- `deploy_roles` tem uma linha por ambiente. A de `demo` vai em `AWS_DEPLOY_ROLE` do `demo`; a de `diary`, no `diary`. O valor começa com `arn:aws:iam::`.

## Gerados por você

`SESSION_SECRET`, um valor novo para cada ambiente. Trocá-lo encerra as sessões abertas:

```powershell
uv run --no-project python -c "import secrets; print(secrets.token_hex(32))"
```

`APP_PASSWORD_HASH`, na raiz do projeto. O comando pede a senha do diário e mostra o valor a guardar. A senha em si não vai para o GitHub:

```powershell
uv run --project backend second-brain hash-password
```

## Chaves de IA

| Nome | Onde criar | Quando usar |
|---|---|---|
| `DEEPINFRA_API_KEY` | [deepinfra.com/dash/api_keys](https://deepinfra.com/dash/api_keys) | sempre, para a busca |
| `ANTHROPIC_API_KEY` | [platform.claude.com/settings/keys](https://platform.claude.com/settings/keys) | `LLM_MODEL=anthropic:...` |
| `OPENAI_API_KEY` | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | `LLM_MODEL=openai:...` |
| `GOOGLE_API_KEY` | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `LLM_MODEL=google_genai:...` |

Crie chaves novas para a AWS, uma por ambiente, em vez de copiar as do `.env`. Assim, apagar uma não afeta o resto.

## Google Cloud

Só para o Muse Ember (`LLM_MODEL=vertex_meta:...`), que hoje fica restrito ao `demo`.

- `GOOGLE_CLOUD_PROJECT`: o **ID do projeto**, na [página inicial do console](https://console.cloud.google.com/home/dashboard). É o mesmo do `.env`.
- `GOOGLE_CREDENTIALS_JSON`: o conteúdo do arquivo `google.tfvars.json`, criado no [passo 3](README.md#3-acesso-ao-google-sem-chave-fixa). Não use uma chave de conta de serviço nem o arquivo do seu login local.

## Grafana Cloud

Pode ficar para depois da primeira publicação. Em [grafana.com](https://grafana.com), abra a sua *stack*, clique em **Configure** no bloco **OpenTelemetry** e gere um token:

- `OTEL_EXPORTER_OTLP_ENDPOINT`: o endereço mostrado, terminado em `/otlp`.
- `OTEL_EXPORTER_OTLP_HEADERS`: o valor mostrado, no formato `Authorization=Basic%20...`. Se vier com um espaço depois de `Basic`, troque-o por `%20`.

Os painéis e alertas estão no [passo 6 do README](README.md#6-grafana-cloud).

## Variáveis

| Nome | Valor sugerido |
|---|---|
| `LLM_MODEL` | `demo`: `vertex_meta:muse-ember-1.1`. `diary`: ainda a definir |
| `MONTHLY_AI_LIMIT_USD` | um número, como `5`. Ao atingir o limite, a IA para até o mês seguinte |
| `LLM_EFFORT` | não preencha; o padrão é `minimal` |
| `EMBEDDING_MODEL` | não preencha; o padrão é o Qwen3 na DeepInfra |
| `DEMO_DAILY_PER_VISITOR` | não preencha; o padrão é 5 perguntas por visitante ao dia |
| `DEMO_DAILY_TOTAL` | não preencha; o padrão é 100 perguntas ao dia, somando todos |
