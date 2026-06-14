# Upgrade Dependency-Track

Dependency-Track applies any required database schema migration automatically on
start-up, so upgrading is a charm refresh. **Always back up the database first**
(see [Back up and restore](how-to-back-up-and-restore.md)).

## Upgrade the charm and workload

Charm revisions are tied to a specific Dependency-Track release. To move to a
newer charm/workload:

```bash
juju refresh dependency-track-api-server --channel latest/stable
juju refresh dependency-track-frontend   --channel latest/stable
```

The API server restarts, runs any outstanding migrations as part of its
start-up init tasks, and reports `active` again once the readiness check passes.
Watch progress with:

```bash
juju status --watch 5s
```

## Order and compatibility

- Upgrade the **API server and frontend together** to keep the REST API and UI
  in step.
- Do not skip major versions unless the upstream
  [release notes](https://github.com/DependencyTrack/dependency-track/releases)
  say it is supported. Migrations are cumulative but very old jumps may need an
  intermediate stop.

## Migrations can take time

On large databases the schema migration on first start of a new version can take
several minutes. During that window the unit stays in `maintenance`
("waiting for the API server to become ready") and the readiness check reports
the workload as not ready — this is expected. Do not interrupt it.

## Rolling back

Downgrades are **not** supported once a migration has run, because the schema has
changed. To roll back, restore the database backup you took before the upgrade
and refresh the charm back to the previous revision:

```bash
juju refresh dependency-track-api-server --revision <previous>
```

## Pinning a revision

For reproducible environments, pin an explicit revision rather than tracking a
channel:

```bash
juju refresh dependency-track-api-server --revision 42
```
