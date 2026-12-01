variable "name" {
  type = string
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}

variable "enable_nat" {
  type        = bool
  default     = false
  description = "NAT gateway bills hourly"
}