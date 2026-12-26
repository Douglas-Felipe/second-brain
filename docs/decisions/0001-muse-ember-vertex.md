# 0001. Muse Ember 1.1 pelo Vertex AI

Status: **pendente do teste real**, que depende de acesso ao Google Cloud.

## Decisão provisória

O Muse Ember 1.1 é o modelo padrão, chamado pelo LangChain (`ChatOpenAI`) no endereço da Responses API do Vertex. O provedor troca por `LLM_MODEL`.

## Conferido na documentação em 26/12/2026

- Está em Preview, só no endereço `global`, sem estado guardado (`store: false`).
- `tool_choice` aceita apenas `auto`.
- O raciocínio não pode ser desligado, e o padrão é `max`. Usamos `low` até medir.
- Os termos da Meta dizem que ela não recebe nem treina com o conteúdo enviado por plataformas de terceiros autorizadas.

## Falta

- [ ] Teste de contrato: `CONTRACT_MODELS=vertex_meta:muse-ember-1.1 uv run --env-file ../.env pytest -m live tests/contract -v`
- [ ] Tempo até o primeiro texto em `minimal`, `low` e `medium`
- [ ] Termos do Google para modelos de parceiros: treinamento, retenção e revisão de abuso

Até lá, só dados fictícios podem ser enviados.
