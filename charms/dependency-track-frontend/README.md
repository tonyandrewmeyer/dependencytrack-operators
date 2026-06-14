# Dependency-Track frontend

[![CharmHub](https://charmhub.io/dependency-track-frontend/badge.svg)](https://charmhub.io/dependency-track-frontend)

A [Juju](https://juju.is) charm that operates the **web frontend** of
[OWASP Dependency-Track](https://dependencytrack.org) v5 on Kubernetes: the
single-page application that provides the user interface, served by nginx.

This charm is part of the [Dependency-Track operators](../../README.md) and is
designed to run alongside the
[`dependency-track-api-server`](../dependency-track-api-server) charm, from which
it learns the API server's external URL and OIDC settings.

## Quick start

```bash
juju deploy dependency-track-frontend
juju integrate dependency-track-frontend dependency-track-api-server
juju integrate dependency-track-frontend:ingress traefik-k8s
```

The frontend becomes `active` once the API server has an external (ingress) URL
to advertise — the browser needs that URL to reach the API directly. See the
[getting-started tutorial](../../docs/tutorial-getting-started.md).

## How it works

The frontend is a static site. At runtime the charm renders `config.json`
(`API_BASE_URL`, OIDC settings) and pushes it into the container, and it adjusts
the SPA's `<base href>` to match the ingress path prefix so assets load
correctly behind path-based routing. nginx serves the result; no rebuild or
reload is needed when configuration changes.

## Integrations

| Endpoint | Interface | Role | Purpose |
|----------|-----------|------|---------|
| `dependency-track` | `dependency_track` | requires | API URL + OIDC from the API server |
| `ingress` | `ingress` | requires | External access via Traefik/nginx |
| `logging` | `loki_push_api` | requires | Log forwarding to Loki |

## Configuration

- `api-url` — optional override of the API server URL (normally provided by the
  relation).
- `api-with-credentials` — send cookies with API requests (cross-origin cookie
  sessions).

## Image

This charm runs the Dependency-Track frontend rock built in
[../../rocks/dependency-track-frontend](../../rocks/dependency-track-frontend).

## Develop

```bash
tox -e lint
tox -e unit
charmcraft pack
```

## License

Apache-2.0. See [LICENSE](LICENSE).
