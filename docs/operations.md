# Guia de operação

O que fazer para recuperar o diário, trocar chaves e agir quando algo falha. Os exemplos usam o ambiente `diary`; para a demonstração, troque por `demo`.

Todos os comandos são para o PowerShell, na raiz do projeto. Os que começam com `aws` precisam de uma sessão aberta com `aws login`.

## O que está protegido

| Dado | Onde há cópia | Até quando |
|---|---|---|
| Anotações (texto e datas) | S3, todo dia às 5h de Brasília | 180 dias |
| Banco inteiro, com conversas e custos | histórico da Neon | 6 horas no plano gratuito, com até 1 GB de mudanças; até 7 dias no plano Launch |
| Vetores da busca | não precisam de cópia | são refeitos a partir do texto |

Os períodos da Neon são da [documentação oficial](https://neon.com/docs/introduction/restore-window), lida em 29/12/2026.

**O que ainda pode se perder:** no plano gratuito, uma anotação criada e apagada entre duas cópias, com menos de um dia de vida, só pode ser recuperada nas 6 horas seguintes. O mesmo vale para um texto trocado no mesmo dia em que foi escrito. Antes de uma mudança arriscada, [faça uma cópia na hora](#fazer-uma-cópia-agora).

Uma anotação excluída continua nas cópias por até 180 dias e volta se uma cópia antiga for restaurada.

## Preparar o terminal

Os comandos `second-brain` abaixo usam o banco que estiver em `DATABASE_URL`. Este trecho pede o endereço sem mostrá-lo na tela:

```powershell
$env:DATABASE_URL = [Net.NetworkCredential]::new('', (Read-Host 'Endereço do banco' -AsSecureString)).Password
$env:APP_ROLE = 'worker'
```

`APP_ROLE=worker` dispensa a senha do diário e o segredo das sessões, que estes comandos não usam. O resto vem do `.env`, onde `EMBEDDING_MODEL` precisa ser o mesmo do ambiente.

Ao terminar, apague os dois:

```powershell
Remove-Item Env:DATABASE_URL, Env:APP_ROLE
```

## Fazer uma cópia agora

Com o [terminal preparado](#preparar-o-terminal):

```powershell
uv run --project backend --env-file .env second-brain export diario.zip
```

O ZIP tem o texto completo do diário, sem criptografia. Guarde-o fora do repositório; o Git ignora arquivos `.zip`, mas não conte só com isso. Ele também abre no Obsidian, com um arquivo Markdown por anotação.

## Restaurar

### Erro percebido em poucas horas

Use o histórico da Neon, que recupera tudo, inclusive as conversas. No console, abra **Backup & Restore**, escolha um horário anterior ao problema e restaure. O endereço do banco não muda, e a Neon guarda o estado atual em outro ramo, para o caso de você se arrepender.

O que foi escrito depois do horário escolhido sai do diário. Se houver algo a salvar, faça uma cópia antes.

### A partir de uma cópia

A importação só funciona em um diário vazio e carrega tudo ou nada. Por isso, restaure em um banco novo. O antigo fica intacto até você conferir o resultado.

1. Baixe a cópia. O primeiro comando mostra o nome do bucket, que termina com o número da conta:

   ```powershell
   aws s3 ls
   ```

   ```powershell
   aws s3 ls s3://second-brain-diary-backups-CONTA/daily/
   ```

   ```powershell
   aws s3 cp s3://second-brain-diary-backups-CONTA/daily/ARQUIVO.zip copia.zip
   ```

2. Na Neon, crie um projeto vazio em `aws-us-east-1` e copie o endereço, com **Connection pooling** desligado.
3. [Prepare o terminal](#preparar-o-terminal) com o endereço **novo** e crie as tabelas:

   ```powershell
   uv run --directory backend alembic upgrade head
   ```

4. Importe. Anote o número de entradas que aparece:

   ```powershell
   uv run --project backend --env-file .env second-brain import copia.zip
   ```

5. Refaça os vetores. Este passo chama a DeepInfra e custa menos de um centavo de dólar para algumas centenas de anotações:

   ```powershell
   uv run --project backend --env-file .env second-brain sweep
   ```

6. No GitHub, troque o segredo `DATABASE_URL` do ambiente e rode **Publicar** com **Aplicar** marcado.
7. Abra o diário, confira a quantidade e faça uma pergunta. Só depois apague o banco antigo.

As conversas e o histórico de custos não vêm na cópia. O gasto do mês recomeça do zero no banco novo, então o limite mensal também.

## Testar a restauração

A cada 6 meses, e antes de guardar anotações de verdade. O teste usa um banco temporário neste computador e não chama a IA.

1. Baixe a cópia mais recente, como no passo 1 acima, para `copia.zip`.
2. Crie o banco temporário e restaure:

   ```powershell
   docker compose up -d --wait db
   ```

   ```powershell
   docker compose exec db createdb -U postgres restore_test
   ```

   ```powershell
   $env:DATABASE_URL = 'postgresql://postgres:postgres@localhost:5432/restore_test'; $env:APP_ROLE = 'worker'
   ```

   ```powershell
   uv run --directory backend alembic upgrade head
   ```

   ```powershell
   uv run --project backend --env-file .env second-brain import copia.zip
   ```

3. Exporte o que foi restaurado e compare com a cópia. O resultado esperado é `True`:

   ```powershell
   uv run --project backend --env-file .env second-brain export conferencia.zip
   ```

   ```powershell
   -not (Compare-Object (tar -xOf copia.zip entries.json) (tar -xOf conferencia.zip entries.json))
   ```

4. Compare o número de entradas com o que o diário mostra. Diferenças só podem vir do que mudou depois da cópia.
5. Apague o banco temporário, os dois arquivos ZIP e as variáveis:

   ```powershell
   docker compose exec db dropdb -U postgres restore_test
   ```

   ```powershell
   Remove-Item copia.zip, conferencia.zip, Env:DATABASE_URL, Env:APP_ROLE
   ```

| Data | O que foi testado | Resultado |
|---|---|---|
| 29/12/2026 | diário fictício exportado e restaurado neste computador | 64 de 64 entradas iguais, com identificador, texto e horários |

Falta testar com uma cópia baixada do S3.

## Trocar chaves e senhas

Em todos os casos: crie o valor novo, troque o segredo no ambiente do GitHub e rode **Publicar** com **Aplicar** marcado. Só depois apague o antigo. Onde criar cada um está em [secrets.md](../infra/secrets.md).

| O que trocar | Cuidado |
|---|---|
| Chaves de IA | troque também no `.env`, se for a mesma |
| `APP_PASSWORD_HASH` ou `SESSION_SECRET` | encerra as sessões abertas; é preciso entrar de novo |
| Senha do banco | ao trocá-la na Neon, a antiga para na hora, e o diário fica fora do ar até a publicação terminar |
| Senha do `grafana_reader` | rode `ALTER ROLE grafana_reader PASSWORD '...'` na Neon e atualize a fonte no Grafana; não precisa publicar |
| Token do Grafana | sem ele, o diário funciona, mas os painéis param de receber registros e rastros |

**Se uma chave vazou,** inverta a ordem: apague a antiga primeiro, mesmo que algo pare. Se ela apareceu em um commit, apagar o commit não basta.

## Quando algo falha

| Sinal | O que fazer |
|---|---|
| **Anotação com falha** | Abra o diário e use **Tentar de novo**. O texto já está salvo |
| **Aviso `failed-messages` por e-mail** | Alguma anotação não foi processada após 5 tentativas da fila. A varredura das 4h de Brasília reenvia o que estiver pendente. Resolvida a causa, esvazie a fila `second-brain-diary-failed` no console do SQS para o alarme voltar ao normal |
| **Aviso `worker-errors` por e-mail** | O processamento, a varredura ou a cópia falhou. Veja os registros (abaixo). Se foi por volta das 5h, a cópia do dia pode não existir: confira no S3 e [faça uma agora](#fazer-uma-cópia-agora) |
| **"Resultado parcial" em muitas respostas** | O provedor de vetores está lento ou fora do ar. Veja **Falhas de IA por provedor** no painel Uso e saúde. A busca por palavras assume sozinha |
| **Limite mensal atingido** | Guardar continua funcionando; perguntas e processamento param até o mês seguinte. Para liberar antes, aumente `MONTHLY_AI_LIMIT_USD` e publique |
| **Página fora do ar** | Veja o estado da [AWS](https://health.aws.amazon.com/health/status) e da [Neon](https://neonstatus.com) e os registros da função `api` |
| **Problema depois de publicar** | Reverta o pull request no GitHub, junte e publique de novo. As mudanças nas tabelas não são desfeitas |

### Ver os registros

No Grafana, em **Explore**, com a fonte que termina em `-logs`:

```
{service_name="second-brain-diary"} != `llm_call`
```

Se o Grafana não tiver nada, use os registros da AWS, guardados por 14 dias:

```powershell
aws logs tail /aws/lambda/second-brain-diary-worker --since 1d --region us-east-1
```

### Parar tudo

Para tirar o diário do ar na hora, por exemplo se alguém estiver usando sem permissão:

```powershell
aws lambda put-function-concurrency --function-name second-brain-diary-api --reserved-concurrent-executions 0 --region us-east-1
```

Para voltar, rode **Publicar** com **Aplicar** marcado, ou:

```powershell
aws lambda delete-function-concurrency --function-name second-brain-diary-api --region us-east-1
```

## O que ainda não foi testado

Os comandos `aws` deste guia, a restauração pelo console da Neon e a restauração de uma cópia do S3. Os demais comandos foram rodados em 29/12/2026 com um diário fictício.
