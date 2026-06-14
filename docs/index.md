# Dependency-Track operator documentation

These charms deploy and operate [Dependency-Track](https://dependencytrack.org)
v5 on Kubernetes with Juju. The product is split into two charms — an API server
and a frontend — backed by PostgreSQL.

## Getting started

- [Tutorial: deploy Dependency-Track](tutorial-getting-started.md) — a full
  deployment from an empty model to a working, observable instance.

## How-to guides (day-2 operations)

- [Expose with ingress and TLS](how-to-ingress-tls.md)
- [Configure single sign-on (OIDC / LDAP)](how-to-configure-sso.md)
- [Scale the API server](how-to-scale.md)
- [Integrate observability (metrics, logs, dashboards)](how-to-observability.md)
- [Back up and restore](how-to-back-up-and-restore.md)
- [Upgrade Dependency-Track](how-to-upgrade.md)

## Reference

- [Operations reference](reference-operations.md) — ports, endpoints, where data
  and secrets live, and the facts an operator needs day to day.

## Architecture in one picture

The frontend is a static single-page app that runs in the user's browser and
calls the API server directly. The API server holds all state in PostgreSQL and
performs the analysis. Both are exposed through an ingress; the frontend is
given the API server's **external** URL so the browser can reach it.

See the [repository README](../README.md) for the architecture diagram.
