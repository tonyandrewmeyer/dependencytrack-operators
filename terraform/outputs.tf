# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

output "app_names" {
  description = "Deployed application names."
  value = {
    api_server = juju_application.api_server.name
    frontend   = juju_application.frontend.name
  }
}

# Integration endpoints the caller should wire up to complete the deployment.
# For example, to relate the API server to PostgreSQL:
#
#   juju integrate <api_server>:database postgresql-k8s
#
# or, in Terraform, with the requires/provides endpoints below.
output "requires" {
  description = "Endpoints this module requires the caller to satisfy."
  value = {
    # Mandatory: a PostgreSQL database for the API server.
    database = { app = juju_application.api_server.name, endpoint = "database" }
    # Recommended: ingress for both components (browser access).
    api_server_ingress = { app = juju_application.api_server.name, endpoint = "ingress" }
    frontend_ingress   = { app = juju_application.frontend.name, endpoint = "ingress" }
    # Optional: object storage for multi-unit API server deployments.
    s3 = { app = juju_application.api_server.name, endpoint = "s3" }
    # Optional: Loki log forwarding.
    api_server_logging = { app = juju_application.api_server.name, endpoint = "logging" }
    frontend_logging   = { app = juju_application.frontend.name, endpoint = "logging" }
  }
}

output "provides" {
  description = "Endpoints this module exposes for observability."
  value = {
    metrics_endpoint  = { app = juju_application.api_server.name, endpoint = "metrics-endpoint" }
    grafana_dashboard = { app = juju_application.api_server.name, endpoint = "grafana-dashboard" }
  }
}
