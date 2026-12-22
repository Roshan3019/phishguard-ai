variable "cluster_id"         { type = string }
variable "vpc_id"            { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "node_type"         { type = string }
variable "num_cache_nodes"   { type = number }

resource "aws_elasticache_subnet_group" "this" {
  name       = "${var.cluster_id}-subnets"
  subnet_ids = var.private_subnet_ids
}

resource "aws_security_group" "redis" {
  name   = "${var.cluster_id}-sg"
  vpc_id = var.vpc_id
  ingress {
    from_port   = 6379
    to_port     = 6379
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]
  }
}

resource "aws_elasticache_replication_group" "this" {
  replication_group_id       = var.cluster_id
  description                = "Redis for PhishGuard"
  engine                     = "redis"
  engine_version             = "7.1"
  node_type                  = var.node_type
  number_cache_clusters      = var.num_cache_nodes
  port                       = 6379
  subnet_group_name          = aws_elasticache_subnet_group.this.name
  security_group_ids         = [aws_security_group.redis.id]
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  automatic_failover_enabled = true
  multi_az_enabled           = true
}

output "endpoint" { value = aws_elasticache_replication_group.this.primary_endpoint_address }
