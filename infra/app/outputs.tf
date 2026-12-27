output "url" {
  value     = aws_lambda_function_url.api.function_url
  sensitive = true
}
