variable "aws_region" {
  type    = string
  default = "eu-central-1"
}

variable "cloudflare_api_token" {
  type      = string
  sensitive = true
}

variable "cloudflare_account_id" {
  type = string
}

variable "cloudflare_zone_id" {
  type = string
}

variable "domain" {
  type    = string
  default = "booking.example.com"
}

variable "load_balancer_hostname" {
  type = string
}
