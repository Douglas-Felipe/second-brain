variable "environment" {
  type = string
  validation {
    condition     = contains(["diary", "demo"], var.environment)
    error_message = "Use diary ou demo."
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "image_tag" {
  type        = string
  description = "Commit que gerou a imagem."
}

variable "settings" {
  type        = map(string)
  description = "Variáveis de ambiente sem segredo, com os nomes do .env.example."
}

variable "secrets" {
  type        = map(string)
  sensitive   = true
  description = "Variáveis de ambiente secretas, com os nomes do .env.example."
}

variable "alert_email" {
  type      = string
  sensitive = true
}

variable "api_concurrency" {
  type        = number
  default     = -1
  description = "Execuções simultâneas da api. -1 usa o limite da conta, que em contas novas já é baixo."
}
