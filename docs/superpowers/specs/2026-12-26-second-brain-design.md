# Segundo cérebro: requisitos e arquitetura

Data: 2026-12-26
Status: aprovado em 2026-12-26. Plano da etapa 1: [2026-12-26-stage-1-text-diary.md](../plans/2026-12-26-stage-1-text-diary.md)

Itens marcados com **(proposta)** foram decididos por quem escreveu o documento e ainda não foram discutidos. Os números das metas também são propostas: serão revistos com as primeiras medições reais.

## 1. Objetivo

Um diário pessoal com IA. O usuário registra o que fez e estudou por texto, áudio ou imagem. Depois pergunta, pede resumos e vê como os temas se conectam.

O projeto serve a dois propósitos:

1. **Portfólio:** um projeto real de IA, de código aberto, que mostre decisões de engenharia e resultados medidos.
2. **Uso diário:** relembrar e revisar o que foi anotado, principalmente estudos.

### Fora do escopo

- Vários usuários, cadastro ou compartilhamento.
- Edição colaborativa ou substituição completa do Obsidian.
- Aplicativo de celular nativo. A interface web deve funcionar no celular.
- Resumos enviados por iniciativa do sistema. O resumo é feito quando o usuário pede.

### O que faria o projeto fracassar

- Perder uma anotação.
- Responder com algo que não está no diário como se estivesse.
- Expor o diário real ou um segredo no repositório público.
- Gerar uma conta de IA ou de nuvem inesperada.

## 2. Etapas

Cada etapa é utilizável sozinha e terá seu próprio plano de implementação.

| Etapa | Entrega |
|---|---|
| 1 | Diário por texto, busca por significado e por palavras, respostas com fontes, custos, eval pequeno, demonstração |
| 2 | Temas, conexões, mapa visual, resumo por tema |
| 3 | Áudio e imagem |
| 4 | Assistente em segundo plano no computador, com ditado |

A etapa 4 é um aplicativo separado e terá um documento próprio. Aqui ela aparece só no que exige das anteriores.

## 3. Requisitos funcionais e critérios de aceite

### Etapa 1: diário, busca e medição

**RF01. Registrar entrada de texto**
A tela tem duas ações separadas, **Guardar** e **Perguntar (proposta)**. Assim, guardar não depende de a IA adivinhar a intenção.
- O texto original é salvo literalmente antes de qualquer chamada de IA.
- Com todos os provedores de IA fora do ar, a entrada ainda é salva e aparece na lista.
- O usuário pode informar uma data diferente de hoje.
- Uma entrada vazia é recusada com uma mensagem clara.

**RF02. Processar a entrada em segundo plano**
- Cada entrada mostra um estado: `pendente`, `processando`, `pronta` ou `falhou`.
- Uma falha temporária é tentada de novo, até 3 vezes. Depois disso a entrada fica como `falhou`, com botão para tentar outra vez.
- Processar a mesma entrada duas vezes não gera trechos duplicados.
- Uma entrada salva que não chegou à fila é reenviada automaticamente em até 24 horas ou na próxima abertura da aplicação.

**RF03. Listar, editar e excluir**
- As entradas aparecem por data, com filtro por período.
- Editar uma entrada refaz a indexação, e a busca deixa de retornar o texto antigo.
- Excluir pede confirmação e remove entrada, trechos, vetores, conexões e arquivos.

**RF04. Perguntar ao diário**
- A resposta aparece aos poucos, enquanto é gerada.
- Toda afirmação sobre o diário cita ao menos uma entrada, com data e link para o original.
- Sem evidência suficiente, o agente diz que não encontrou e não completa com conhecimento geral.
- Perguntas com tempo, como "o que estudei semana passada?", usam a data da entrada no fuso configurado.
- Uma pergunta de continuação considera a conversa atual.

**RF05. Busca por significado, com reserva por palavras**
- Usa a busca vetorial. A textual, em português, entra quando faltam vetores ([decisão 0003](../../decisions/0003-vector-search.md)).
- Cada anotação ocupa no máximo 2 dos 8 resultados.
- Encontra tanto uma paráfrase quanto um termo exato, como uma sigla ou nome de biblioteca.
- A busca textual ignora acentos e maiúsculas.
- Se a API de embeddings falhar, a busca textual continua e a interface avisa que o resultado é parcial.

**RF06. Trocar o modelo de IA por configuração**
- Trocar entre Muse Ember, Claude, GPT e Gemini exige apenas mudar `LLM_MODEL` e a credencial do provedor.
- A mesma bateria de testes de contrato passa nos quatro.
- Uma configuração inválida impede a inicialização e informa a variável com problema, sem mostrar seu valor.
- Trocar o modelo de embeddings exige executar um comando de reindexação. O sistema nunca mistura vetores de modelos diferentes na mesma busca.

**RF07. Acompanhar custos, uso e desempenho**
- Cada chamada de IA registra operação, modelo, tokens, custo, duração e resultado, inclusive quando falha.
- Painéis no Grafana mostram custo por dia, modelo e operação, tempo mediano (p50) e lento (p95), falhas e uso da cota.
- A partir de uma pergunta lenta ou com erro, é possível ver o tempo de cada passo (busca, modelo, banco) e os logs correspondentes.
- O custo de uma chamada nos painéis é igual ao registrado no banco.
- A aplicação mostra apenas o gasto do mês e a cota restante, sem depender do Grafana.
- Com o Grafana fora do ar, a aplicação continua funcionando.
- Um modelo sem preço cadastrado aparece como "custo desconhecido", nunca como zero.

**RF08. Limitar gastos**
- O limite mensal de IA é definido por variável de ambiente.
- Ao atingir 80%, a interface avisa.
- Ao atingir 100%, perguntas e processamento param. Guardar entradas continua funcionando, e elas ficam pendentes.
- O limite é conferido antes de cada chamada. Chamadas simultâneas podem ultrapassá-lo em, no máximo, o custo das que já estavam em andamento.

**RF09. Exportar os dados**
- Um comando gera um arquivo ZIP com entradas em Markdown e JSON, mais os anexos.
- O Markdown abre no Obsidian. A partir da etapa 2, os temas viram links `[[tema]]`.
- A exportação pode ser importada em uma instalação vazia sem perder entradas.

**RF10. Entrar no sistema**
- Todo acesso ao diário exige login de um único usuário.
- Após 5 tentativas erradas em 15 minutos, novas tentativas são bloqueadas temporariamente.
- Nenhuma rota da API retorna dados do diário sem sessão válida, e um teste automático cobre todas as rotas.

**RF11. Demonstração pública**
- Fica em instalação separada, com banco, arquivos, chaves e cota próprios.
- Usa somente anotações públicas que explicam o próprio projeto ([demo/projeto.md](../../../demo/projeto.md)) e não aceita gravação.
- Tem limite diário de perguntas por visitante e no total.
- Ao atingir a cota, mostra um aviso e mantém a navegação pelas anotações.

### Etapa 2: temas e conexões

**RF12. Identificar temas**
- Cada entrada recebe de 0 a 5 temas sugeridos.
- O sistema reaproveita temas existentes: "embedding" e "embeddings" não viram dois temas.
- O usuário pode adicionar, remover, renomear e juntar temas.
- Reprocessar uma entrada não desfaz correções do usuário.

**RF13. Conectar temas**
Há três tipos de conexão, diferenciados na tela:
- **Observada:** os dois temas aparecem na mesma entrada. O peso é o número de entradas em comum.
- **Sugerida:** temas de significado próximo que nunca apareceram juntos. O usuário aceita ou rejeita.
- **Manual:** criada pelo usuário.

Critérios:
- Toda conexão observada abre as entradas que a justificam.
- Uma sugestão rejeitada não volta.

**RF14. Mapa visual**
- Mostra temas como pontos e conexões como linhas, com busca e filtro por período.
- Selecionar um tema mostra suas entradas e vizinhos.
- Com 300 temas e 1.000 conexões, continua utilizável em um computador comum.
- As mesmas informações existem em lista, acessível por teclado e leitor de tela.

**RF15. Resumir um tema**
- O usuário pede o resumo por botão ou pergunta.
- O resumo cita as entradas, mostra o período coberto e lista temas conectados.
- Se houver entradas demais para uma chamada, o sistema informa quantas foram usadas ou resume em partes. Nunca corta em silêncio.

### Etapa 3: áudio e imagem

**RF16. Registrar áudio**
- Aceita gravação no navegador e envio de arquivo, até 10 minutos ou 25 MB **(proposta)**.
- O áudio original é guardado antes da transcrição.
- O usuário pode corrigir a transcrição, e a busca passa a usar a versão corrigida.
- O modelo de transcrição tem configuração própria (`STT_MODEL`).

**RF17. Registrar imagem**
- Aceita JPEG, PNG e WebP de até 10 MB **(proposta)**, com legenda opcional.
- O sistema extrai o texto visível e uma descrição curta, ambos editáveis e pesquisáveis.
- Dados de localização embutidos na imagem são removidos antes do envio à IA.

### Etapa 4: assistente em segundo plano

**RF18. Ditar pelo computador**
- Um atalho inicia e encerra a gravação, com indicação visível de que o microfone está ativo.
- Sem internet, a gravação fica guardada localmente e é enviada depois, sem duplicar.
- Usa a mesma API da interface web, com um token próprio que pode ser revogado.

## 4. Requisitos não funcionais

| ID | Requisito | Meta e verificação |
|---|---|---|
| RNF01 | Tempo para guardar texto | p95 até 1 s com a aplicação ativa |
| RNF02 | Tempo até o início da resposta | p95 até 4 s com a aplicação ativa, até 10 s após ficar parada |
| RNF03 | Tempo de processamento | texto pronto em até 30 s; áudio de 5 min em até 2 min (p95) |
| RNF04 | Custo | até US$ 10/mês em uso leve: 5 perguntas, 3 entradas e 5 min de áudio por dia |
| RNF05 | Durabilidade | cópia semanal no S3, com restauração testada antes do uso com dados reais e a cada 6 meses |
| RNF06 | Segredos | só em variáveis de ambiente; varredura automática bloqueia o merge |
| RNF07 | Privacidade | texto do diário não aparece em logs, erros ou rastros externos; um teste automático verifica isso |
| RNF08 | Portabilidade | o sistema inteiro roda com `docker compose up`, sem conta na AWS ou na Neon |
| RNF09 | Qualidade | verificação de estilo, tipos, testes e eval de busca obrigatórios em cada PR |
| RNF10 | Acessibilidade | navegação por teclado e contraste WCAG AA |
| RNF11 | Idioma | interface e diário em português; código em inglês; README em português e inglês **(proposta)** |

As entradas criadas desde a última cópia semanal dependem da durabilidade da Neon e do histórico de restauração do plano usado. Esse intervalo deve ser conferido antes do uso real.

## 5. Abordagens consideradas

| Abordagem | A favor | Contra |
|---|---|---|
| **Python + Postgres (escolhida)** | ecossistema de IA e evals, poucas peças | duas linguagens, com React na interface |
| TypeScript + Postgres | uma linguagem só | menos opções para evals |
| Qdrant + Neo4j + Redis | mostra mais ferramentas | mais custo, manutenção e cópias dos dados |

| Hospedagem | Infraestrutura/mês estimada | Motivo |
|---|---|---|
| **Lambda + S3 + Neon (escolhida)** | US$ 0 a 1 | cotas gratuitas e processamento por fila |
| Lightsail | US$ 12 | servidor para manter |
| Lambda + RDS | US$ 14, mais rede | o banco encarece |
| Render + Neon | US$ 0 a 7 | plano gratuito sem processos em segundo plano |

## 6. Arquitetura

```
Navegador (React)
   │ HTTPS                      │ envio direto de áudio e imagem
   ▼                            ▼
Lambda "api"  ──── fila SQS   S3 (anexos e cópias)
FastAPI em Docker     │         │
   │                  ▼         │
   │            Lambda "worker" ┘
   │            mesma imagem Docker
   ▼                  ▼
Postgres na Neon: entradas, trechos, vetores, temas, conexões, custos
   │
APIs externas: LLM, embeddings, transcrição

Lambdas ── OpenTelemetry (rastros e logs, sem conteúdo) ──► Grafana Cloud
Postgres (só `llm_usage` e estados) ◄── leitura ── Grafana Cloud
```

### Guardar

1. A API salva a entrada como `pendente` e responde.
2. Envia o identificador para a fila.
3. O worker transcreve ou descreve o anexo, quando houver.
4. Divide o texto em trechos, gera vetores e extrai temas.
5. Em uma transação, substitui os trechos antigos e marca a entrada como `pronta`.

Áudio e imagem vão do navegador direto para o S3 por um endereço temporário, porque o Lambda limita cada chamada a 6 MB.

A verificação de entradas perdidas roda uma vez por dia e na abertura da aplicação. Uma verificação mais frequente manteria o banco acordado e gastaria a cota gratuita.

### Perguntar

1. O modelo recebe a pergunta e três ferramentas somente de leitura: buscar trechos, listar por período e consultar tema (etapa 2).
2. A busca pega os 20 melhores resultados vetoriais e os 20 textuais, junta por posição (*Reciprocal Rank Fusion*) e devolve os 8 melhores.
3. O modelo responde com os identificadores das fontes. O servidor remove citações que não vieram da busca.
4. O ciclo é limitado a 5 chamadas de ferramenta.

O conteúdo de entradas, imagens e áudios é tratado como dado, não como instrução. Como as ferramentas só leem, um texto malicioso não consegue alterar nem apagar o diário.

### Dados principais

| Tabela | Conteúdo |
|---|---|
| `entries` | texto original, data, tipo, estado |
| `attachments` | caminho do arquivo, tipo, texto extraído e corrigido |
| `chunks` | trecho, vetor, índice textual, modelo de embedding |
| `themes`, `entry_themes` | temas e associações, com origem automática ou manual |
| `theme_links` | conexões sugeridas e manuais, com decisão do usuário |
| `conversations`, `messages` | conversas e fontes citadas |
| `llm_usage` | operação, modelo, tokens, custo, duração, resultado |

Conexões observadas são calculadas a partir de `entry_themes`, sem cópia. A busca vetorial começa exata, sem índice aproximado, porque um diário pessoal tem poucos milhares de trechos. O índice entra se a busca passar de 200 ms.

## 7. Tecnologias

| Parte | Escolha |
|---|---|
| API e worker | Python, FastAPI, SQLAlchemy, Alembic |
| Interface | React, TypeScript e Vite, servidos pela própria API |
| Modelos | LangChain, usado apenas para chamar modelos e ferramentas |
| Busca | pgvector e busca textual do Postgres em português, com `unaccent` |
| Resposta e extração de temas | Muse Ember 1.1 pelo Vertex AI, escolha provável do usuário |
| Embeddings | Qwen3-Embedding-8B na DeepInfra, com 1.024 dimensões |
| Transcrição | Whisper large v3 turbo na Groq como ponto de partida |
| Observabilidade | OpenTelemetry na aplicação; Grafana Cloud com Tempo (rastros) e Loki (logs) |
| Testes | pytest e Playwright |
| Infraestrutura | Terraform **(proposta)** |
| CI/CD | GitHub Actions |

Os modelos são pontos de partida. O eval decide os definitivos.

**Muse Ember 1.1** (conferido em 26/12/2026): o Vertex AI cobra US$ 0,07 por milhão de tokens de entrada, US$ 0,35 de saída e US$ 0,002 de entrada em cache. O modelo não consta na lista oficial do Amazon Bedrock. A aplicação continua na AWS e apenas chama o Vertex. Se o modelo chegar ao Bedrock, a troca é por configuração. No Vertex, ele está em Preview, só no endereço global e só pela Responses API. Os termos da Meta dizem que ela não recebe nem treina com o conteúdo enviado por plataformas de terceiros autorizadas; falta ler os termos do Google.

**Embeddings:** Qwen3-Embedding-8B é a escolha inicial, e `voyage-4` entra só como comparação no eval de busca, feita no dataset em português antes de indexar o diário real. Os dois usam 1.024 dimensões. No Qwen3, a pergunta leva uma instrução curta e o documento não.

LangChain não controla a busca nem o banco. O armazenamento e a fila têm duas implementações cada: S3 e SQS na nuvem, disco e execução local no Docker Compose. É isso que permite cumprir o RNF08.

## 8. Segurança, segredos e privacidade

- Segredos ficam no GitHub Secrets, em ambientes separados para diário e demonstração, e chegam ao Lambda como variáveis de ambiente no deploy.
- O repositório contém apenas `.env.example`, com nomes e sem valores reais.
- O GitHub acessa a AWS por OIDC, com credencial temporária, sem chave fixa.
- O estado do Terraform pode conter segredos. Fica em bucket privado e criptografado, nunca no Git.
- PRs de forks não recebem segredos nem fazem deploy.
- A senha é guardada como hash em variável de ambiente. A sessão usa cookie `HttpOnly`, `Secure` e `SameSite`.
- Os buckets são privados, com endereços temporários de até 15 minutos.
- O Grafana usa um usuário próprio do Postgres, somente leitura e restrito a visões sem texto do diário.
- O Lambda tem limite de execuções simultâneas, e a AWS tem alerta de orçamento desde o primeiro deploy.

**Antes de usar o diário real**, é preciso conferir a política de dados de cada provedor. A documentação do MongoDB, dona da Voyage, diz que dados enviados podem ser usados para melhorar os modelos e que isso é ajustado nas configurações da organização. O uso para treinamento deve estar desativado antes do primeiro envio. Trocar de provedor exige repetir essa conferência. A DeepInfra, que hospeda o Qwen3, declara que não armazena as entradas nem treina com elas, exceto por retenção curta em chamadas em lote, que não serão usadas.

## 9. Observabilidade

| O que acompanhar | Origem | Onde ver |
|---|---|---|
| Custo, tokens, cota, tempo por modelo | tabela `llm_usage` | Grafana, lendo o Postgres |
| Tempo de cada passo de uma pergunta ou processamento | rastros OpenTelemetry | Grafana Tempo |
| Erros e eventos | logs estruturados com o identificador do rastro | Grafana Loki |
| Entradas pendentes ou com falha, tamanho do banco | Postgres | Grafana |

O custo vem do Postgres, e não dos rastros, porque a cota do RF08 precisa de um valor exato que não expire.

### Painéis

1. **Gastos:** mês atual contra o limite, projeção do mês, custo por modelo, operação e dia.
2. **Desempenho:** p50 e p95 até o início da resposta, da resposta completa e de cada passo.
3. **Uso e saúde:** perguntas e entradas por dia, falhas por provedor, entradas pendentes.

Os painéis e alertas ficam versionados em `observability/`. A demonstração usa os mesmos painéis com os próprios dados, e o README mostra imagens deles.

### Alertas

- Gasto em 80% e 100% do limite mensal.
- Entrada que falhou após 3 tentativas.
- Mais de 10% das chamadas de IA com erro em 1 hora, com ao menos 5 chamadas.

A aplicação emite esses eventos como logs, e os alertas são avaliados no Loki. Alertas que consultassem o Postgres o tempo todo manteriam o banco acordado e gastariam a cota gratuita. Pelo mesmo motivo, os painéis não atualizam sozinhos por padrão.

### Regras

- Rastros e logs levam identificadores, tamanhos, modelo, tempo e resultado. Nunca pergunta, resposta, trecho, tema ou nome de arquivo.
- A instrumentação das chamadas de IA é própria, para garantir que nenhuma biblioteca envie o conteúdo automaticamente.
- O rastro continua da API para o worker pela fila.
- A aplicação envia direto ao Grafana Cloud, com destino definido pelas variáveis padrão `OTEL_EXPORTER_OTLP_*`. Trocar de ferramenta não muda o código.
- Uma falha no envio não atrasa nem derruba a resposta. O envio tem tempo máximo curto.
- No Docker Compose, a imagem `grafana/otel-lgtm` oferece Grafana, Loki e Tempo locais. Ela é destinada a desenvolvimento, não a produção.

### Cota gratuita

O Grafana Cloud gratuito inclui 50 GB de logs e 50 GB de rastros por mês, com 14 dias de histórico e 3 usuários. O histórico de custos não tem esse limite, pois fica no Postgres.

Métricas separadas no Prometheus ficam para quando os dados acima não responderem a uma pergunta concreta. Com um usuário, rastros e Postgres já fornecem tempo, uso e custo.

## 10. Avaliação (evals)

### Dataset público

- Um diário fictício em português, com cerca de 60 entradas ao longo de 6 meses. A demonstração usa outro conteúdo, sobre o próprio projeto.
- 30 perguntas na etapa 1: 24 com resposta no diário e 6 sem resposta.
- As 24 cobrem fato direto, paráfrase, termo exato, período e resumo de várias entradas.
- Cada pergunta registra as entradas corretas e os pontos que a resposta deve conter.

Um segundo dataset, com perguntas sobre o diário real, pode existir em `evals/private/`. A pasta é ignorada pelo Git, e os resultados não são publicados.

### Metas iniciais

| Medida | Meta |
|---|---|
| Entradas corretas entre os 8 resultados (recall@8) | pelo menos 85% |
| Busca principal (vetorial) contra a textual e a híbrida | no máximo uma pergunta (1/24) abaixo da melhor em recall@8 |
| Afirmações sustentadas pelas fontes | pelo menos 90% |
| Perguntas sem resposta corretamente recusadas | pelo menos 5 de 6 |

Com 30 perguntas, uma única mudança altera o resultado em alguns pontos. O dataset cresce com cada erro encontrado no uso, sempre reescrito de forma fictícia.

### Execução

- **Em todo PR:** eval de busca com vetores salvos no repositório, sem chave de API e sem custo.
- **Sob demanda:** eval das respostas, com outro modelo como avaliador. O custo estimado aparece antes da execução.
- **Conferência humana:** ao menos 20 notas do avaliador são comparadas com notas do usuário antes de confiar nele.
- **No README:** tabela comparando Muse Ember, Claude, GPT e Gemini em qualidade, custo e tempo, com data e versão dos modelos.

Na etapa 2, o dataset ganha temas e conexões esperados. Um banco de grafos só será considerado se houver perguntas importantes que as tabelas do Postgres não consigam responder. Na etapa 3, ganha áudios e imagens próprios ou de licença livre.

## 11. Critérios para concluir a etapa 1

- RF01 a RF11 atendidos, com testes automáticos.
- Metas de eval atingidas ou revistas com justificativa registrada.
- Exportação restaurada com sucesso em uma instalação vazia.
- Sistema iniciado do zero em outra máquina seguindo apenas o README.
- Os três painéis e os alertas funcionando com dados reais de uso.
- Demonstração no ar e README com arquitetura, resultados e custos reais.
- Decisões técnicas principais registradas em `docs/decisions/`.

## 12. Riscos

| Risco | Tratamento |
|---|---|
| Conta gratuita nova da AWS fecha em até 6 meses e perde os dados | mudar para o plano pago antes do uso real, mantendo as cotas permanentes |
| Demonstração usada para gerar custo | cota própria, limite por visitante e de execuções simultâneas |
| Provedor muda preço ou encerra modelo | troca por configuração e novo eval |
| Diferenças entre provedores no uso de ferramentas | testes de contrato do RF06 |
| Banco gratuito da Neon limitado a 1 GB | anexos no S3; painel mostra o tamanho do banco |
| Rastros perdidos quando o Lambda congela após responder | envio forçado ao fim de cada execução, validado na primeira tarefa de observabilidade |
| Projeto grande demais para terminar | cada etapa é utilizável e publicada sozinha |

## 13. Decisões propostas para revisão

1. Ações separadas para **Guardar** e **Perguntar**.
2. Demonstração em instalação separada e somente leitura.
3. Licença MIT.
4. Terraform para a infraestrutura.
5. Interface em português e README nos dois idiomas.
6. Limites de 10 minutos por áudio e 10 MB por imagem.
7. Fuso horário configurável, com `America/Sao_Paulo` como padrão.
8. Cópia de segurança semanal.
9. Grafana Cloud e OpenTelemetry no lugar do Langfuse e de um painel próprio.

## 14. Decisões que ficam para a implementação

- Tamanho dos trechos e limite de evidência suficiente, calibrados pelo eval.
- Biblioteca do mapa visual.
- Regiões da AWS e da Neon, próximas entre si.
- Organização interna do código e versões das dependências.

## 15. Pontos a confirmar antes do deploy

- Preços da AWS na região escolhida. O de S3 usado na estimativa (cerca de US$ 0,023 por GB ao mês) veio de fonte secundária.
- Preço da transcrição na Groq, também de fonte secundária.
- Política de dados de cada provedor de IA, incluindo o Muse Ember no Vertex AI.
- Uso do Muse Ember no Vertex pelo LangChain: identificador do modelo, ferramentas e saída estruturada.
- Autenticação do Lambda no Google Cloud, de preferência com credencial temporária em vez de chave fixa.
- Período de restauração incluído no plano da Neon.

## Referências

- [Preços do Claude](https://platform.claude.com/docs/en/about-claude/pricing)
- [Preços da Neon](https://neon.com/pricing) e [extensões](https://neon.com/docs/extensions/pg-extensions)
- [Conta gratuita da AWS](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
- [Preços do Lambda](https://aws.amazon.com/lambda/pricing/) e [limites](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)
- [Preços do SQS](https://aws.amazon.com/sqs/pricing/)
- [FastAPI no Lambda](https://aws.github.io/aws-lambda-web-adapter/examples/fastapi.html)
- [Modelos no LangChain](https://docs.langchain.com/oss/python/langchain/models)
- [Preços do Muse Ember no Vertex AI](https://cloud.google.com/model-garden/partner-models/pricing)
- [Muse Ember 1.1 no Google Cloud](https://docs.cloud.google.com/gemini/platform/models/partner-models/meta/muse-ember-1-1) e [termos da Meta](https://dev.meta.ai/legal/terms-of-service)
- [Modelos do Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards.html)
- [Qwen3-Embedding-8B](https://huggingface.co/Qwen/Qwen3-Embedding-8B), [preço](https://deepinfra.com/Qwen/Qwen3-Embedding-8B) e [dados na DeepInfra](https://docs.deepinfra.com/account/data-privacy)
- [Preços da Voyage](https://docs.voyageai.com/docs/pricing)
- [Comparação de embeddings no RTEB](https://arxiv.org/html/2612.02850)
- [Uso de dados na Voyage](https://www.mongodb.com/docs/voyageai/management/model-training-data/)
- [Preços do Grafana Cloud](https://grafana.com/pricing/)
- [Envio por OpenTelemetry ao Grafana Cloud](https://grafana.com/docs/grafana-cloud/send-data/otlp/send-data-otlp/)
- [Postgres como fonte de dados no Grafana](https://grafana.com/docs/grafana/latest/datasources/postgres/configure/)
- [Grafana, Loki e Tempo em uma imagem Docker](https://github.com/grafana/docker-otel-lgtm)
