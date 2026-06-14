# Expose with ingress and TLS

Both Dependency-Track components are web services and are exposed through an
ingress. Because the frontend is a single-page app that runs in the browser and
calls the API server **directly**, the API server must be reachable from users'
browsers too — not only from inside the cluster. The charms handle this: the API
server publishes its external (ingress) URL to the frontend, which bakes it into
the SPA's runtime config.

## Basic ingress with Traefik

```bash
juju deploy traefik-k8s --channel latest/stable --trust
juju integrate dependency-track-api-server:ingress traefik-k8s
juju integrate dependency-track-frontend:ingress   traefik-k8s
```

Find the URLs:

```bash
juju run traefik-k8s/0 show-proxied-endpoints
```

The frontend charm automatically adjusts the SPA's base path to match the
ingress path prefix, so path-based routing works out of the box.

## TLS

Terminate TLS at Traefik so both components are served over HTTPS (the API
server's URL is advertised to the frontend with the correct scheme, so the
browser uses `https`). Provide certificates with a TLS provider charm, for
example `self-signed-certificates` for testing or an ACME/`lego`-based provider
for real certificates:

```bash
juju deploy self-signed-certificates
juju integrate traefik-k8s self-signed-certificates
```

For production, set Traefik's `external_hostname` to a DNS name you control and
use a certificate authority your users trust.

## Hardening CORS

By default the API server allows any origin (`cors-allowed-origins="*"`), which
lets the frontend call it from wherever it is served. Once you know the
frontend's stable URL, restrict it:

```bash
juju config dependency-track-api-server cors-allowed-origins=https://dtrack.example.com
```

## Host-based vs path-based routing

Traefik's default is path-based routing (`https://host/model-app`). That works
with these charms. If you prefer clean per-service hostnames
(`https://dtrack.example.com`, `https://api.dtrack.example.com`), configure
Traefik for subdomain routing and set its `external_hostname`; the frontend's
base path then collapses to `/`.
