variable "api_origin_dns" { type = string }
variable "env"            { type = string }

resource "aws_wafv2_web_acl" "api" {
  name        = "phishguard-${var.env}-waf"
  description = "WAF for PhishGuard API"
  scope       = "REGIONAL"
  default_action { allow {} }

  # Common rule sets
  rule {
    name     = "AWSManagedRulesCommonRuleSet"
    priority = 1
    override_action { none {} }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"
      }
    }
    visibility_config { cloudwatch_metrics_enabled = true, metric_name = "common", sampled_requests_enabled = true }
  }

  # Rate limit
  rule {
    name     = "RateLimit"
    priority = 2
    action { block {} }
    statement {
      rate_based_statement { limit = 2000, aggregate_key_type = "IP" }
    }
    visibility_config { cloudwatch_metrics_enabled = true, metric_name = "ratelimit", sampled_requests_enabled = true }
  }

  visibility_config { cloudwatch_metrics_enabled = true, metric_name = "waf", sampled_requests_enabled = true }
}

resource "aws_cloudfront_distribution" "api" {
  enabled             = true
  comment             = "PhishGuard API ${var.env}"
  default_cache_behavior {
    target_origin_id       = "api"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"  # CachingDisabled managed policy
  }
  origin {
    domain_name = var.api_origin_dns
    origin_id   = "api"
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
    }
  }
  restrictions { geo_restriction { restriction_type = "none" } }
  viewer_certificate { cloudfront_default_certificate = true }
}

output "cloudfront_domain" { value = aws_cloudfront_distribution.api.domain_name }
output "waf_arn"           { value = aws_wafv2_web_acl.api.arn }
