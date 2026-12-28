# O estado fica no bucket que esta própria pasta cria. Na primeira vez, siga o README.
# Os papéis de deploy só acessam `demo/` e `diary/`, então não leem este estado.
terraform {
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    region       = "us-east-1"
    use_lockfile = true
  }
}
