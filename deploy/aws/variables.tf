variable "name" {
  description = "Prefix for resource names."
  type        = string
  default     = "rootpath"
}

variable "vpc_id" {
  description = "VPC to run in. It needs an internet gateway attached, which CloudFront requires even though nothing routes through it."
  type        = string
}

variable "subnet_id" {
  description = "Private dual-stack subnet for the server. Needs outbound IPv6 and a route to the S3 gateway endpoint."
  type        = string
}

variable "s3_endpoint_id" {
  description = "S3 gateway endpoint of the VPC. The app bundle can only be downloaded through it."
  type        = string
}

variable "s3_prefix_list_id" {
  description = "Prefix list of the S3 gateway endpoint, for the outbound firewall rule."
  type        = string
}

variable "admin_security_group_id" {
  description = "Security group of the EC2 Instance Connect Endpoint that may reach SSH."
  type        = string
}

variable "domain_name" {
  description = "Domain to serve the app on. Null uses the free *.cloudfront.net address."
  type        = string
  default     = null
}

variable "hosted_zone_id" {
  description = "Route 53 hosted zone of domain_name. Required with domain_name."
  type        = string
  default     = null
}

variable "username" {
  description = "Login name for the web page."
  type        = string
  default     = "student"

  validation {
    condition     = can(regex("^[A-Za-z0-9._-]+$", var.username))
    error_message = "Use letters, digits, dots, dashes and underscores only."
  }
}

variable "instance_type" {
  description = "Arm (Graviton) instance type. Below 1 GB of memory the practice machine is unlikely to fit."
  type        = string
  default     = "t4g.micro"
}

variable "lab_memory" {
  description = "Memory limit for the practice machine. Leave about 400 MB for the server itself."
  type        = string
  default     = "600m"
}

variable "running_hours" {
  description = "Optional cron schedules to start and stop the server, to save on instance hours. Null runs it all the time."
  type = object({
    start    = string
    stop     = string
    timezone = string
  })
  default = null
}
