variable "cluster_name"       { type = string }
variable "vpc_id"            { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "kafka_version"      { type = string }

resource "aws_msk_cluster" "this" {
  cluster_name           = var.cluster_name
  kafka_version          = var.kafka_version
  number_of_broker_nodes = 3
  broker_node_group_info {
    instance_type   = "kafka.m5.large"
    client_subnets  = var.private_subnet_ids
    security_groups = [aws_security_group.kafka.id]
    storage_info { ebs_storage_volume { size_in_gb = 100 } }
  }
  encryption_info {
    encryption_in_transit { client_broker = "TLS", in_cluster = true }
    encryption_at_rest_kms_key_arn = ""
  }
}

resource "aws_security_group" "kafka" {
  name   = "${var.cluster_name}-sg"
  vpc_id = var.vpc_id
  ingress {
    from_port   = 9092
    to_port     = 9092
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]
  }
  ingress {
    from_port   = 9094
    to_port     = 9094
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]
  }
}

output "bootstrap_brokers" { value = aws_msk_cluster.this.bootstrap_brokers }
