# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

variable "model" {
  description = "Name of the Juju model to deploy into. The model must already exist."
  type        = string
}

variable "app_name_api_server" {
  description = "Application name for the Dependency-Track API server."
  type        = string
  default     = "dependency-track-api-server"
}

variable "app_name_frontend" {
  description = "Application name for the Dependency-Track frontend."
  type        = string
  default     = "dependency-track-frontend"
}

variable "channel" {
  description = "Charmhub channel to deploy both Dependency-Track charms from."
  type        = string
  default     = "latest/stable"
}

variable "api_server_revision" {
  description = "Optional charm revision for the API server (null tracks the channel)."
  type        = number
  default     = null
}

variable "frontend_revision" {
  description = "Optional charm revision for the frontend (null tracks the channel)."
  type        = number
  default     = null
}

variable "api_server_units" {
  description = "Number of API server units. Use S3 file storage when greater than 1."
  type        = number
  default     = 1
}

variable "frontend_units" {
  description = "Number of frontend units."
  type        = number
  default     = 1
}

variable "api_server_config" {
  description = "Configuration options for the API server charm."
  type        = map(string)
  default     = {}
}

variable "frontend_config" {
  description = "Configuration options for the frontend charm."
  type        = map(string)
  default     = {}
}

variable "api_server_constraints" {
  description = "Juju constraints for the API server (it benefits from generous memory)."
  type        = string
  default     = "arch=amd64 mem=4096M"
}

variable "frontend_constraints" {
  description = "Juju constraints for the frontend."
  type        = string
  default     = "arch=amd64"
}
