variable "identifier"         { type = string }
variable "vpc_id"            { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "db_name"           { type = string }
variable "username"          { type = string }
variable "instance_class"    { type = string }
variable "multi_az"          { type = bool, default = true }

resource "aws_db_subnet_group" "this" {
  name       = "${var.identifier}-subnets"
  subnet_ids = var.private_subnet_ids
}

resource "aws_security_group" "rds" {
  name   = "${var.identifier}-sg"
  vpc_id = var.vpc_id
  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]
  }
}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "aws_db_instance" "this" {
  identifier              = var.identifier
  engine                  = "postgres"
  engine_version          = "15.6"
  instance_class          = var.instance_class
  allocated_storage       = 100
  max_allocated_storage   = 1000
  storage_encrypted       = true
  db_name                 = var.db_name
  username                = var.username
  password                = random_password.db.result
  db_subnet_group_name    = aws_db_subnet_group.this.name
  vpc_security_group_ids  = [aws_security_group.rds.id]
  multi_az                = var.multi_az
  backup_retention_period = 14
  deletion_protection     = true
  skip_final_snapshot     = false
  apply_immediately       = false
}

output "endpoint" { value = aws_db_instance.this.endpoint }
output "password_secret" {
  value     = random_password.db.result
  sensitive = true
}
