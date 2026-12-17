variable "db_name" { type = string }
variable "db_username" { type = string }
variable "alert_email" { type = string }

variable "investigator" {
  description = "Optional external API investigator; only a secret ARN and model ID, never an API key."
  type        = object({ secret_arn = string, model = string })
  default     = null
}
