variable "name" { type = string }
variable "subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "db_name" { type = string }
variable "db_username" { type = string }

# which subnets the database may use
resource "aws_db_subnet_group" "this" {
  name       = var.name
  subnet_ids = var.subnet_ids
}

resource "aws_db_instance" "this" {
  identifier        = var.name
  engine            = "postgres"
  instance_class    = "db.t4g.micro"
  allocated_storage = 20
  storage_encrypted = true

  db_name                     = var.db_name
  username                    = var.db_username
  manage_master_user_password = true # stored in Secrets Manager

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [var.security_group_id]
  publicly_accessible    = false

  multi_az                  = false # dev: single copy saves credits
  backup_retention_period   = var.backup_retention_days
  skip_final_snapshot       = !var.protect_data
  deletion_protection       = var.protect_data
  final_snapshot_identifier = var.protect_data ? "${var.name}-final" : null
}

output "address" {
  value = aws_db_instance.this.address
}

output "secret_arn" {
  value = aws_db_instance.this.master_user_secret[0].secret_arn
}
variable "backup_retention_days" {
  type    = number
  default = 1
}
variable "protect_data" {
  type    = bool
  default = false
}
