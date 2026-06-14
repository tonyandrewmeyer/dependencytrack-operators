# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.
#
# Reusable Terraform module for the Dependency-Track product. It deploys the two
# Dependency-Track charms and relates them to each other. PostgreSQL, ingress,
# and observability are intentionally left to the caller (see outputs.tf for the
# integration endpoints to use), so that this module composes cleanly with
# whatever PostgreSQL, Traefik, and COS deployments already exist in the model.

resource "juju_application" "api_server" {
  name        = var.app_name_api_server
  model       = var.model
  units       = var.api_server_units
  constraints = var.api_server_constraints
  config      = var.api_server_config

  charm {
    name     = "dependency-track-api-server"
    channel  = var.channel
    revision = var.api_server_revision
    base     = "ubuntu@24.04"
  }
}

resource "juju_application" "frontend" {
  name        = var.app_name_frontend
  model       = var.model
  units       = var.frontend_units
  constraints = var.frontend_constraints
  config      = var.frontend_config

  charm {
    name     = "dependency-track-frontend"
    channel  = var.channel
    revision = var.frontend_revision
    base     = "ubuntu@24.04"
  }
}

# The frontend learns the API server's external URL and OIDC settings over this
# relation.
resource "juju_integration" "frontend_to_api_server" {
  model = var.model

  application {
    name     = juju_application.frontend.name
    endpoint = "dependency-track"
  }

  application {
    name     = juju_application.api_server.name
    endpoint = "dependency-track"
  }
}
