# Dependency-Track Terraform module

This module deploys the two Dependency-Track charms
(`dependency-track-api-server` and `dependency-track-frontend`) and relates them
to each other, using the [Juju Terraform provider](https://registry.terraform.io/providers/juju/juju/latest/docs).

It deliberately does **not** deploy PostgreSQL, ingress, or the observability
stack, so that it composes cleanly with whatever already exists in your model.
The `requires` and `provides` outputs tell you which endpoints to wire up.

## Usage

```hcl
module "dependency_track" {
  source = "github.com/tonyandrewmeyer/dependencytrack-operator//terraform"

  model   = "dependency-track"
  channel = "latest/stable"

  api_server_config = {
    telemetry-enabled = "false"
  }
}
```

After `terraform apply`, complete the deployment by relating the module's
`requires` endpoints. At minimum, the API server needs PostgreSQL:

```bash
juju integrate dependency-track-api-server:database postgresql-k8s
```

For browser access, relate both components to an ingress, and for observability,
relate the API server to the Canonical Observability Stack:

```bash
juju integrate dependency-track-api-server:ingress   traefik-k8s
juju integrate dependency-track-frontend:ingress     traefik-k8s
juju integrate dependency-track-api-server:metrics-endpoint  prometheus
juju integrate dependency-track-api-server:grafana-dashboard grafana
juju integrate dependency-track-api-server:logging           loki
```

## Scaling

To run more than one API server unit, set `api_server_units` and switch file
storage to S3 (local storage is not shared between units):

```hcl
api_server_units  = 3
api_server_config = { file-storage = "s3" }
```

then relate `dependency-track-api-server:s3` to an `s3-integrator`.

## Inputs and outputs

See `variables.tf` and `outputs.tf`. The `requires` output enumerates the
endpoints you must (or may) satisfy; `provides` enumerates the observability
endpoints the module exposes.
