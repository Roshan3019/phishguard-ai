# Terraform root for the PhishGuard cloud footprint.
# This is a single-env "live" module that composes sub-modules.
# Per-env isolation is done with separate state files / workspaces.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws    = { source = "hashicorp/aws",    version = "~> 5.50" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  backend "s3" {
    bucket         = "phishguard-tf-state"
    key            = "prod/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "phishguard-tf-lock"
    encrypt        = true
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region"  { type = string, default = "us-east-1" }
variable "environment" { type = string, default = "prod" }
variable "cluster_name" { type = string, default = "phishguard-prod" }

# --- Networking (minimal) ---
module "vpc" {
  source     = "./modules/vpc"
  cidr_block = "10.50.0.0/16"
  azs        = ["us-east-1a", "us-east-1b", "us-east-1c"]
  env_prefix = var.environment
}

# --- EKS cluster ---
module "eks" {
  source             = "./modules/eks"
  cluster_name       = var.cluster_name
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  public_subnet_ids  = module.vpc.public_subnet_ids
  min_size           = 3
  max_size           = 30
  desired_size       = 6
  instance_types     = ["m6i.xlarge", "m6a.xlarge"]
}

# --- RDS Postgres (Multi-AZ) ---
module "rds" {
  source             = "./modules/rds"
  identifier         = "phishguard-${var.environment}"
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  db_name            = "phish"
  username           = "phish_admin"
  instance_class     = "db.r6g.large"
  multi_az           = true
}

# --- Elasticache Redis (cluster mode) ---
module "redis" {
  source             = "./modules/elasticache"
  cluster_id         = "phishguard-${var.environment}"
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  node_type          = "cache.r6g.large"
  num_cache_nodes    = 3
}

# --- S3 for raw data + model artifacts ---
module "s3" {
  source      = "./modules/s3"
  bucket_name = "phishguard-${var.environment}-data"
  kms_key_arn = module.kms.key_arn
}

# --- KMS ---
module "kms" {
  source      = "./modules/kms"
  description = "KMS for PhishGuard data encryption (${var.environment})"
  alias       = "alias/phishguard-${var.environment}"
}

# --- MSK Kafka for events ---
module "kafka" {
  source             = "./modules/msk"
  cluster_name       = "phishguard-${var.environment}"
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  kafka_version      = "3.6.0"
}

# --- CloudFront + WAF in front of API ---
module "edge" {
  source          = "./modules/cloudfront_waf"
  api_origin_dns  = module.eks.api_endpoint
  env             = var.environment
}

# --- Secrets Manager entries (placeholders; populated by deploy) ---
resource "aws_secretsmanager_secret" "jwt" {
  name                    = "phishguard/${var.environment}/jwt"
  kms_key_id              = module.kms.key_arn
  recovery_window_in_days = 7
}

output "cluster_name" { value = module.eks.cluster_name }
output "api_endpoint" { value = module.eks.api_endpoint }
