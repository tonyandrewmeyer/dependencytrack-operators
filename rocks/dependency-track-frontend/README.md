# Dependency-Track frontend rock

An Ubuntu-based [rock](https://documentation.ubuntu.com/rockcraft/) that serves
the Dependency-Track single-page web application with nginx, run unprivileged
under Pebble.

## What it contains

- The upstream built SPA, downloaded from the release artifact
  `frontend-dist.zip`, laid out at `/opt/owasp/dependency-track-frontend`.
- nginx from the Ubuntu archive (security-patched).
- A self-contained `nginx.conf` (and site config) that listens on port 8080,
  serves the SPA with HTML5 history-mode routing, and keeps all writable paths
  off the read-only rock filesystem so nginx runs as the unprivileged
  `_daemon_` user.
- A Pebble service (`nginx`) and a readiness check.

Runtime configuration (`config.json`: the API URL and OIDC settings) and the
SPA base path are managed by the `dependency-track-frontend` charm, which pushes
them into the running container.

## Build

```bash
cd rocks/dependency-track-frontend
rockcraft pack
```

This produces `dependency-track-frontend_<version>_<arch>.rock`.

## Use with the charm locally

Import the rock into your Kubernetes cluster's image store and deploy the charm
against it. For Canonical Kubernetes (containerd):

```bash
sudo /snap/k8s/current/bin/ctr -n k8s.io images import \
  --index-name docker.io/dependencytrack/frontend-rock:5.0.1 \
  dependency-track-frontend_5.0.1_amd64.rock

juju deploy ./dependency-track-frontend_amd64.charm \
  --resource frontend-image=docker.io/dependencytrack/frontend-rock:5.0.1
```

For published charms, push the rock to an OCI registry and set it as the
`frontend-image` resource.

## Updating to a new Dependency-Track release

Bump `version` and the `frontend-dist.zip` URL in `rockcraft.yaml` to the new
release tag, then rebuild.
