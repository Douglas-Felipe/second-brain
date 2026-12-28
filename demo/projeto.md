Atualizado em: 2026-12-27

Anotações do ambiente de demonstração. Cada título vira uma anotação, e a primeira aparece no topo da lista. Ao publicar o `demo`, o conteúdo de lá é trocado por este.

## O que é este projeto

O Segundo cérebro é um diário pessoal com inteligência artificial. A pessoa anota o que fez e estudou e depois pergunta em linguagem comum. O sistema procura nas anotações e responde citando de quais delas tirou cada informação.

Esta demonstração usa o próprio diário para explicar o projeto: as anotações contam como ele funciona, quais tecnologias usa e por que cada escolha foi feita. Exemplos de perguntas: "Por que Postgres?", "Como funciona a busca?", "Quanto custa por mês?".

O código é aberto, com licença prevista MIT, em github.com/Douglas-Felipe/second-brain.

## Objetivos do projeto

O projeto tem dois objetivos. O primeiro é ser um portfólio: um sistema real de IA, de código aberto, que mostre decisões de engenharia e resultados medidos. O segundo é o uso no dia a dia: relembrar e revisar o que foi estudado e ver como os temas se conectam, em uma ideia parecida com a do Obsidian.

Quatro coisas fariam o projeto fracassar: perder uma anotação, responder com algo que não está no diário como se estivesse, expor o diário real ou um segredo no repositório público, e gerar uma conta inesperada de IA ou de nuvem.

## Quem fez e como foi desenvolvido

O projeto é de Douglas Felipe, que definiu os objetivos, escolheu entre as alternativas e aprovou cada etapa. O desenvolvimento teve o Claude Code, da Anthropic, como assistente de programação.

O caminho foi: documento de requisitos com critérios de aceite, comparação de arquiteturas, plano dividido em tarefas, testes escritos antes do código e um registro curto de cada decisão técnica. Cada tarefa ganhou um ramo e um pull request próprios no GitHub.

## O que já funciona hoje

A etapa 1, o diário por texto, já funciona. Ela inclui: guardar, editar, excluir e filtrar anotações por período; perguntar e receber respostas com fontes clicáveis; login de um único usuário; modo demonstração somente leitura; controle de custos com limite mensal; exportar, importar e copiar os dados; medições de qualidade; e publicação na AWS.

Ainda não existem: temas e mapa de conexões, áudio, imagem e assistente por voz. Eles estão nas próximas etapas.

## Próximas etapas

Etapa 2: identificar temas em cada anotação, conectar os temas entre si, mostrar um mapa visual e resumir um tema.

Etapa 3: anotar por áudio, com transcrição automática, e por imagem, com extração do texto visível.

Etapa 4: um assistente em segundo plano no computador, para ditar anotações com um atalho.

Também falta conectar o Grafana Cloud à versão publicada e reduzir o tempo de resposta.

## Visão geral da arquitetura

O navegador conversa com uma aplicação em FastAPI, que também entrega a interface em React. O Postgres guarda tudo: anotações, vetores, conversas, custos e tentativas de login.

Ao guardar uma anotação, ela vai para uma fila, e um segundo processo gera os vetores. Ao perguntar, um modelo de linguagem decide o que buscar, lê as anotações encontradas e escreve a resposta com as fontes.

Na AWS, são duas funções Lambda com a mesma imagem Docker: a "api", que atende as pessoas, e a "worker", que processa a fila e as tarefas agendadas.

## Linguagens e ferramentas usadas

Servidor: Python 3.13, FastAPI, SQLAlchemy, Alembic para as migrações do banco e LangChain para conversar com os modelos.

Interface: TypeScript, React e Vite.

Banco: PostgreSQL com a extensão pgvector.

Infraestrutura: Docker, Terraform, AWS Lambda, SQS, S3, EventBridge e Neon.

Qualidade: pytest, Playwright, ruff, mypy, eslint, gitleaks e GitHub Actions.

Observabilidade: OpenTelemetry e Grafana, com Loki para registros e Tempo para rastros.

## Por que Python no servidor

Foram comparadas três opções: Python com Postgres, TypeScript com Postgres e um conjunto de peças especializadas, com Qdrant, Neo4j e Redis.

O Python venceu pelo ecossistema de IA e de avaliação de modelos. O TypeScript teria a vantagem de uma linguagem só, no servidor e na interface. As peças especializadas mostrariam mais ferramentas, mas seriam um exagero para um diário de uma pessoa e dariam mais trabalho para manter.

## Por que Postgres para tudo

O PostgreSQL guarda as anotações, os vetores, as conversas e os custos. Com a extensão pgvector, ele também faz a busca por significado, e a busca por palavras em português já vem nele.

Usar um banco só evita sincronizar dados entre sistemas: quando uma anotação é apagada, os trechos e vetores dela somem juntos. Também é mais barato e mais simples de copiar. Um banco vetorial separado, como o Qdrant, ou um de grafos, como o Neo4j, só entraria se uma medição mostrasse ganho.

## Por que Neon

A Neon hospeda o PostgreSQL. Ela foi escolhida pelo custo: o plano gratuito atende o volume de um diário, e o banco dorme quando ninguém usa. O RDS, banco gerenciado da AWS, custaria cerca de 14 dólares por mês, mais rede.

Como é um Postgres comum, dá para mudar de provedor sem reescrever o sistema. A demonstração e o diário real usam bancos separados.

## Por que AWS Lambda

No Lambda, a cobrança é pelo tempo de uso, e a cota gratuita permanente cobre com folga um diário pessoal. Um servidor sempre ligado custaria a partir de 12 dólares por mês.

A desvantagem é a partida: depois de um tempo sem visitas, a primeira espera uma instância nova, o que levou de 3,5 a 4,4 segundos nas medições. A aplicação roda em Docker, com o Lambda Web Adapter, então pode ir para outro lugar com poucas mudanças.

## Por que LangChain e troca de modelos

Um requisito do projeto é não ficar preso a um fornecedor de IA. Com o LangChain, trocar entre Muse Ember, Claude, GPT e Gemini exige só mudar a variável LLM_MODEL e a chave do provedor.

O LangChain é usado apenas para conversar com os modelos. A busca, o banco e o controle do agente são código próprio, mais fácil de entender e de testar.

## Qual modelo responde às perguntas

Nesta demonstração, quem responde é o Muse Ember 1.1, da Meta, chamado pelo Vertex AI do Google Cloud. Ele foi escolhido pelo preço: 0,07 dólar por milhão de tokens de entrada e 0,35 por milhão de saída.

Ele ainda está em Preview, e os termos do Google pedem que ofertas nessa fase não sejam usadas com dados pessoais. Por isso, ele fica restrito à demonstração e aos testes. O diário real vai usar outro modelo, ainda não escolhido.

## Qual modelo gera os vetores

Os vetores, também chamados de embeddings, são gerados pelo Qwen3-Embedding-8B, hospedado na DeepInfra, com 1.024 dimensões. Um vetor é uma lista de números que representa o significado de um texto.

Ele foi comparado com o voyage-4 e os dois empataram na busca que o diário usava na época. O Qwen3 ficou pela privacidade e por ter pesos abertos: dá para trocar de hospedagem, ou rodar localmente, sem trocar de modelo. O preço é de 0,01 dólar por milhão de tokens.

## Como funciona a resposta a uma pergunta

A técnica se chama RAG, geração de resposta apoiada em busca. O modelo recebe a pergunta e duas ferramentas: buscar por assunto e listar anotações por período. Ele decide qual usar, com no máximo 5 consultas por pergunta.

Depois, escreve a resposta usando só o que encontrou e cita a anotação de cada afirmação. O sistema confere as citações e descarta as que não correspondem a uma anotação consultada. O texto aparece aos poucos na tela.

Se não houver evidência, a resposta é que a informação não foi encontrada, sem completar com conhecimento geral.

## Como funciona a busca

A busca principal é por significado: a pergunta vira um vetor, e o Postgres devolve os trechos com vetores mais próximos. Assim, ela encontra a anotação mesmo quando a pergunta usa outras palavras.

A busca por palavras, em português e sem diferenciar acentos, é a reserva. Ela entra quando o provedor de vetores falha ou demora mais de 5 segundos, e a tela avisa que o resultado pode estar incompleto.

São até 8 trechos por busca, com no máximo 2 da mesma anotação, para uma anotação longa não ocupar o espaço das outras.

## Por que não usar busca híbrida

O plano inicial era a busca híbrida, que junta significado e palavras. Ela foi construída e medida, e ficou um pouco atrás da busca só por significado: 98,6% contra 99,4% das anotações certas entre os 8 primeiros resultados.

O motivo é que a busca por palavras traz anotações que apenas repetem termos comuns da pergunta. Por isso, a busca por significado virou a principal, e a por palavras ficou de reserva. A híbrida continua no código só para comparação.

## Por que dividir as anotações em trechos

Uma anotação longa é dividida em trechos de até 1.200 caracteres, com 150 de sobreposição entre um e outro. Cada trecho ganha o próprio vetor, porque um vetor único de um texto longo mistura assuntos.

Foram testados 800, 1.200 e 2.000 caracteres, e os três encontraram as mesmas anotações. O de 2.000 envia mais texto ao modelo, e o de 800 pode entregar pedaços incompletos. Sem diferença na busca, ficou 1.200.

## O que acontece ao guardar uma anotação

O texto é salvo no banco antes de qualquer chamada de IA. Assim, mesmo com todos os provedores fora do ar, nada se perde.

Depois, a anotação entra em uma fila e passa por quatro estados possíveis: pendente, processando, pronta ou falhou. Uma falha temporária é tentada de novo, até 3 vezes. Uma varredura diária reenvia o que tiver ficado para trás.

Por isso, Guardar e Perguntar são botões separados: guardar nunca depende da IA.

## Fila e tarefas agendadas

Na AWS, a fila é o SQS. Cada mensagem leva só o número da anotação, nunca o texto. Mensagens que falham 5 vezes vão para uma fila separada, que dispara um aviso por e-mail.

O EventBridge aciona duas tarefas: a varredura diária de anotações pendentes e a cópia de segurança semanal, guardada em um bucket privado do S3 por 180 dias.

No computador, a mesma aplicação usa uma fila interna e uma pasta comum, sem precisar da AWS.

## Organização do código em camadas

O servidor segue uma arquitetura em camadas, com as dependências apontando para dentro. O domínio tem as regras e não conhece banco, web nem IA. A aplicação tem os casos de uso, como guardar, buscar e perguntar. A infraestrutura fala com o Postgres, os provedores de IA e a AWS. A apresentação tem as rotas e a linha de comando.

A interface em React segue as mesmas quatro camadas. Um import na direção errada quebra um teste no servidor ou a verificação do eslint na interface.

## Interface

A interface é feita em React com TypeScript e funciona em computador e celular. Ela tem o campo para escrever, a lista de anotações com filtro por período e a conversa, em que cada fonte abre a anotação original.

Testes automáticos em um navegador real conferem o uso só pelo teclado, a tela de 375 pixels e as regras de acessibilidade WCAG AA. O texto escrito não se perde se o servidor falhar no meio do caminho.

## Segurança e login

O diário tem um único usuário, com senha guardada como hash Argon2. Após 5 tentativas erradas em 15 minutos, o acesso é bloqueado por um tempo. Um teste automático confere que nenhuma rota devolve dados sem login.

As anotações enviadas ao modelo são tratadas como dados, nunca como ordens, para reduzir o risco de um texto malicioso mudar o comportamento do assistente.

A demonstração não tem login porque só permite leitura e fica em uma instalação separada, com banco e chaves próprios.

## Segredos em um repositório público

O código é público, então nenhuma chave fica nele. Os segredos são variáveis de ambiente, guardadas no GitHub separadamente para a demonstração e para o diário.

O GitHub acessa a AWS, e a AWS acessa o Google, com credenciais temporárias, sem chave fixa. A cada mudança, o gitleaks procura segredos em todo o histórico e bloqueia a entrada do código se achar algum. O bloqueio foi testado com uma chave falsa.

## Privacidade

O texto do diário nunca vai para registros, mensagens de erro ou rastros, e um teste automático confere isso. O Grafana recebe só números, como tempo, custo e quantidade de tokens.

Trechos do diário passam pelos provedores de IA, porque eles precisam ler o texto para gerar vetores e respostas. Por isso, os termos de uso de dados de cada um foram pesquisados antes da escolha.

Nesta demonstração, as perguntas ficam guardadas no banco dela. Não escreva dados pessoais aqui.

## Observabilidade

Cada chamada de IA registra operação, modelo, tokens, custo, duração e resultado. O OpenTelemetry envia rastros e registros ao Grafana, que tem três painéis: gastos, desempenho, e uso e saúde. A partir de uma pergunta lenta, dá para ver quanto tempo levou cada passo.

Há alertas para gastos perto do limite e para falhas. Os painéis e alertas ficam versionados no repositório.

Hoje isso funciona no ambiente local. A ligação com o Grafana Cloud na versão publicada ainda está pendente.

## Quanto custa manter

Nas medições, cada pergunta custou cerca de 0,0004 dólar em IA com o Muse Ember, ou seja, 2.500 perguntas por 1 dólar. A infraestrutura da demonstração foi estimada em menos de 0,50 dólar por mês, porque Lambda, filas e banco cabem nas cotas gratuitas.

O valor muda com o modelo: com um modelo maior nas respostas, a IA passa a ser quase todo o custo. Os números da infraestrutura são estimativas, ainda sem um mês completo de uso.

## Limite de gastos

Existe um limite mensal de gastos com IA. Em 80%, a interface avisa. Em 100%, as perguntas e o processamento param, mas guardar anotações continua funcionando.

O limite é conferido antes de cada chamada. A demonstração tem ainda um limite de 5 perguntas por visitante e 100 no total por dia. Na AWS, um orçamento de 5 dólares envia avisos por e-mail, mas não desliga os serviços.

## Como a qualidade é medida

A qualidade é medida com um diário fictício de 62 anotações e 30 perguntas, diferente deste. São fatos diretos, paráfrases, termos exatos, períodos, perguntas que juntam várias anotações e 6 perguntas sem resposta, para ver se o sistema admite que não sabe.

Há duas medições. A da busca confere se as anotações certas aparecem, roda a cada mudança no código e não custa nada, porque os vetores estão salvos. A das respostas usa um modelo de outro fabricante, o Claude Sonnet 5.6, como avaliador.

## Resultados das medições

Busca: 99,4% das anotações certas entre os 8 primeiros resultados. A meta era 85%.

Respostas do Muse Ember: 99,3% das afirmações sustentadas pelas anotações citadas, com meta de 90%, e recusa correta nas 6 perguntas sem resposta.

O avaliador automático concordou com uma pessoa em 87,5% das notas, em uma amostra de 20 respostas.

São medições de 26 de dezembro de 2026, com um conjunto pequeno e fictício. Um diário real, com textos longos, pode ter resultado pior.

## Tempo de resposta

A meta é começar a responder em até 4 segundos em 95% das perguntas, e ela ainda não foi cumprida. Na melhor medição, 21 de 30 perguntas ficaram dentro da meta, com mediana de 3 segundos.

A causa principal é o número de rodadas: a cada busca, o modelo é chamado de novo. A segunda é a oscilação do provedor de vetores. Uma tentativa de reduzir as rodadas foi medida, não melhorou o tempo e foi desfeita.

## Testes automáticos e integração contínua

O servidor tem mais de 250 testes, que usam um Postgres de verdade e modelos de IA falsos, então não custam nada. A interface tem 24 testes em navegador.

A cada pull request, o GitHub Actions confere estilo, tipos, testes, qualidade da busca, arquivos do Terraform e segredos. O código só entra no ramo principal se as verificações obrigatórias passarem.

## Como é a publicação

A infraestrutura é descrita em Terraform, em duas partes. Uma cria a base da conta, com as permissões, e é aplicada à mão uma única vez. A outra cria cada ambiente e é aplicada pelo GitHub Actions.

A publicação é manual e, por padrão, só mostra o que mudaria. Ao aplicar, a ordem é: imagem Docker, migrações do banco, funções e um teste de que a aplicação responde. O papel usado pelo GitHub não consegue criar nem ampliar permissões.

## Principais dificuldades e aprendizados

O avaliador automático reprovou respostas certas na primeira medição porque não recebia as datas das anotações. A nota subiu de 84% para 100% depois da correção: também é preciso testar a medição.

A busca híbrida parecia a escolha óbvia, mas perdeu na medição para a mais simples.

Um conjunto com notas reais mostrou um problema que o fictício escondia: uma nota longa ocupava quase todo o resultado da busca.

## Como rodar no próprio computador

É preciso ter Docker. Depois de clonar o repositório, copie o arquivo .env.example para .env, preencha as chaves dos provedores de IA, a senha e o segredo das sessões, e rode docker compose up. O sistema inteiro sobe, com banco e Grafana, sem conta na AWS ou na Neon.

O arquivo .env.example explica cada variável.

## Limitações conhecidas

O diário atende uma única pessoa, sem cadastro nem compartilhamento. A lista mostra até 200 anotações por vez. Editar uma anotação apaga as respostas antigas que a citavam. Se o provedor de vetores cair, a busca por palavras encontra bem menos: 65% das anotações certas nas medições.

A demonstração é somente leitura e pode demorar alguns segundos a mais na primeira visita.
