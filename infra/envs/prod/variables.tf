variable "db_name" { type = string }
variable "db_username" { type = string }
variable "alert_email" { type = string }
variable "certificate_arn" {
  type        = string
  nullable    = false
  description = "Issued ACM certificate in ap-southeast-2; domain validation must be complete"
}
variable "image" {
  type        = string
  description = "Existing ECR image URI pinned by sha256 digest"
  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.image))
    error_message = "Production requires an immutable image digest."
  }
}
