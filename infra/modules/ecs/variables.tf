variable "name" { type = string }
variable "image" { type = string }
variable "subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "target_group_arn" { type = string }
variable "db_host" { type = string }
variable "db_name" { type = string }
variable "db_secret_arn" { type = string }
variable "queue_url" { type = string }
variable "queue_arn" { type = string }

variable "worker_desired_count" {
  type    = number
  default = 1
}

variable "assign_public_ip" {
  type    = bool
  default = true
}
