# Dependency-Track API server

[![CharmHub](https://charmhub.io/dependency-track-api-server/badge.svg)](https://charmhub.io/dependency-track-api-server)

A [Juju](https://juju.is) charm that operates the **API server** of
[OWASP Dependency-Track](https://dependencytrack.org) v5 on Kubernetes — the
REST API, web context, and embedded analysis engine that perform vulnerability
analysis, policy evaluation, and notifications.

This charm is part of the [Dependency-Track operators](../../README.md). It is
designed to run alongside the
[`dependency-track-frontend`](../dependency-track-frontend) charm.

## Quick start

```bash
juju deploy postgresql-k8s --channel 14/stable --trust
juju deploy dependency-track-api-server
juju integrate dependency-track-api-server:database postgresql-k8s
```

The API server becomes `active` once PostgreSQL is ready; the database schema is
created and migrated automatically on first start. See the
[getting-started tutorial](../../docs/tutorial-getting-started.md) for the full
deployment including the frontend, ingress, and observability.

## Integrations

| Endpoint | Interface | Role | Purpose |
|----------|-----------|------|---------|
| `database` | `postgresql_client` | requires | PostgreSQL (mandatory) |
| `ingress` | `ingress` | requires | External access via Traefik/nginx |
| `s3` | `s3` | requires | Object storage for files (needed for >1 unit) |
| `logging` | `loki_push_api` | requires | Log forwarding to Loki |
| `metrics-endpoint` | `prometheus_scrape` | provides | Prometheus metrics |
| `grafana-dashboard` | `grafana_dashboard` | provides | Grafana dashboards |
| `dependency-track` | `dependency_track` | provides | API URL + OIDC to the frontend |

## Key configuration

`metrics-enabled`, `log-level`, `bcrypt-rounds`, `telemetry-enabled`,
`cors-allowed-origins`, `file-storage` (`local`/`s3`/`memory`), the `oidc-*` and
`ldap-*` options, and an `extra-config` escape hatch for any other
Dependency-Track property. The LDAP bind password is supplied as a Juju user
secret via `ldap-bind-password`. Run `juju config dependency-track-api-server`
for the full list, or see the
[SSO](../../docs/how-to-configure-sso.md) and
[operations reference](../../docs/reference-operations.md) guides.

## Scaling

The v5 API server scales horizontally; the charm shares one encryption key
across units. Use S3 file storage when running more than one unit — see
[Scale the API server](../../docs/how-to-scale.md).

## Develop

```bash
tox -e lint        # ruff + codespell + pyright
tox -e unit        # ops.testing unit tests
charmcraft pack    # build the charm
```

The container image is the upstream `dependencytrack/apiserver` release; see
[../../rocks/dependency-track-api-server](../../rocks/dependency-track-api-server)
for the rationale.

## License

Apache-2.0. See [LICENSE](LICENSE).
