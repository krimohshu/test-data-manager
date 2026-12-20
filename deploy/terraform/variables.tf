variable "name" {
  description = "Short name used in resource names"
  type        = string
  default     = "tdm"
}

variable "location" {
  type    = string
  default = "uksouth"
}

variable "acr_name" {
  description = "Globally unique, alphanumeric only"
  type        = string
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "api_keys" {
  description = "API keys accepted in the X-API-Key header (one per team/pipeline)"
  type        = list(string)
  sensitive   = true
}

variable "min_replicas" {
  type    = number
  default = 0
}

variable "bootstrap_image" {
  description = "Placeholder image for the first apply, before the pipeline has pushed to ACR"
  type        = string
  default     = "mcr.microsoft.com/k8se/quickstart:latest"
}

variable "tags" {
  type    = map(string)
  default = { app = "test-data-manager" }
}
