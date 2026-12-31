output "url" {
  description = "Address of the app."
  value       = "https://${coalesce(var.domain_name, aws_cloudfront_distribution.app.domain_name)}"
}

output "username" {
  description = "Login name for the web page."
  value       = var.username
}

output "password" {
  description = "Password for the web page."
  value       = random_password.login.result
  sensitive   = true
}

output "instance_id" {
  description = "The server, for start, stop and SSH."
  value       = aws_instance.server.id
}
