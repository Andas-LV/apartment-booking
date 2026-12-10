# DNS + CDN + защита: proxied = трафик идёт через Cloudflare
resource "cloudflare_dns_record" "api" {
  zone_id = var.cloudflare_zone_id
  name    = var.domain
  type    = "CNAME"
  content = var.load_balancer_hostname
  proxied = true
  ttl     = 1
}

resource "cloudflare_r2_bucket" "media" {
  account_id = var.cloudflare_account_id
  name       = "apartments-media"
}

resource "cloudflare_turnstile_widget" "signup" {
  account_id = var.cloudflare_account_id
  name       = "signup"
  domains    = [var.domain]
  mode       = "managed"
}

# Rate limit на краю: боты не доходят до приложения
resource "cloudflare_ruleset" "rate_limit" {
  zone_id = var.cloudflare_zone_id
  name    = "api rate limit"
  kind    = "zone"
  phase   = "http_ratelimit"

  rules = [{
    action     = "block"
    expression = "starts_with(http.request.uri.path, \"/api/v1/auth/\")"
    ratelimit = {
      characteristics     = ["ip.src", "cf.colo.id"]
      period              = 10
      requests_per_period = 20
      mitigation_timeout  = 10
    }
  }]
}
