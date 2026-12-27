# Infraestrutura na AWS

| Pasta | O que cria | Quem aplica |
|---|---|---|
| `bootstrap/` | bucket do estado, repositório de imagens, papéis, orçamento de US$ 5 | você, uma vez, no seu computador |
| `app/` | um ambiente completo: funções, fila, agendamentos, cópias e avisos | o GitHub, pelo fluxo **Publicar** |

São dois ambientes separados: `demo` (público, somente leitura) e `diary` (o diário real). Todas as permissões ficam no `bootstrap`, então o deploy não consegue criar nem ampliar papéis.

O repositório é público, e os registros dos fluxos também. Nenhum valor secreto deve entrar em arquivos `.tf` ou em variáveis comuns do GitHub.

## 1. Base da conta

Com o Terraform e a AWS CLI instalados e a sessão aberta (`aws login`), dentro de `infra/bootstrap`:

Na primeira vez, o bucket do estado ainda não existe. Renomeie `backend.tf` para `backend.tf.off` e rode:

```powershell
terraform init
```

```powershell
terraform apply -var budget_email=SEU_EMAIL
```

Depois, volte o nome para `backend.tf` e mova o estado para o bucket, respondendo `yes`:

```powershell
terraform init -migrate-state -backend-config="bucket=second-brain-state-CONTA_AWS"
```

Em outro computador, basta o último comando, sem `-migrate-state`. O estado contém o seu e-mail e o número da conta, mas nenhuma chave.

Um fork precisa trocar `github_subject`. O valor vem de `gh api repos/DONO/REPOSITORIO/actions/oidc/customization/sub`.

## 2. Banco

Na Neon, um projeto por ambiente, na região `aws-us-east-1`. Use o endereço de conexão no segredo `DATABASE_URL`. As migrações rodam no deploy.

## 3. Acesso ao Google sem chave fixa

Só para `LLM_MODEL=vertex_meta:...`. Troque `CONTA_AWS`, `PROJETO` e `NUMERO_DO_PROJETO`. O exemplo libera apenas a função `api` do ambiente `demo`.

```powershell
gcloud services enable iam.googleapis.com sts.googleapis.com aiplatform.googleapis.com --project=PROJETO
```

```powershell
gcloud iam workload-identity-pools create second-brain --location=global --project=PROJETO
```

```powershell
gcloud iam workload-identity-pools providers create-aws aws-lambda --workload-identity-pool=second-brain --location=global --account-id=CONTA_AWS --project=PROJETO --attribute-mapping="google.subject=assertion.arn,attribute.aws_role=assertion.arn.extract('assumed-role/{role_name}/')"
```

```powershell
gcloud projects add-iam-policy-binding PROJETO --role=roles/aiplatform.user --member="principalSet://iam.googleapis.com/projects/NUMERO_DO_PROJETO/locations/global/workloadIdentityPools/second-brain/attribute.aws_role/second-brain-demo-api"
```

```powershell
gcloud iam workload-identity-pools create-cred-config projects/NUMERO_DO_PROJETO/locations/global/workloadIdentityPools/second-brain/providers/aws-lambda --aws --output-file=google.tfvars.json
```

O conteúdo do último arquivo vai no segredo `GOOGLE_CREDENTIALS_JSON`. Ele não contém chave. Este acesso ainda não foi validado no Lambda.

## 4. Ambientes no GitHub

Em **Settings → Environments**, crie `demo` e `diary`. Nos dois, limite **Deployment branches** a `main`. No `diary`, marque também **Required reviewers**.

O que preencher em cada um e onde conseguir está em [secrets.md](secrets.md). Não use o Muse Ember no `diary` enquanto ele estiver em Preview ([decisão 0001](../docs/decisions/0001-muse-ember-vertex.md)).

## 5. Publicar

Em **Actions → Publicar**, rode primeiro com **Aplicar** desmarcado e leia o que mudaria. Depois, rode de novo com **Aplicar** marcado. Na primeira vez, confirme a assinatura dos avisos no e-mail recebido.

## Limites conhecidos

- **O orçamento só avisa.** A AWS não interrompe os serviços ao passar de US$ 5.
- **Contas novas têm poucas execuções simultâneas.** Por isso `api_concurrency` começa em `-1`, que usa o limite da conta.
- **A nova versão das tabelas entra antes da nova versão das funções.** Uma migração precisa funcionar com o código anterior.
