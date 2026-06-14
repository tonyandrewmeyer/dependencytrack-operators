# Scale the API server

The Dependency-Track v5 API server is horizontally scalable: its embedded
analysis engine coordinates work across all units through the shared database,
so adding units increases analysis throughput and API/UI capacity.

## Before you scale: object storage

By default `file-storage` is `local`, which stores uploaded BOMs and generated
files on each unit's own `data` storage. That is **not shared** between units, so
with more than one unit a file uploaded to one unit would be invisible to the
others. Before scaling beyond one unit, switch to S3 object storage:

```bash
juju deploy s3-integrator
juju config s3-integrator endpoint=<endpoint> bucket=dependency-track region=<region>
juju run s3-integrator/leader sync-s3-credentials access-key=<key> secret-key=<secret>

juju integrate dependency-track-api-server:s3 s3-integrator
juju config dependency-track-api-server file-storage=s3
```

The charm refuses to mis-store: if you set `file-storage=s3` without an S3
relation it stays blocked, and it logs a warning if you run multiple units while
still on `local` storage.

## Scale out

```bash
juju scale-application dependency-track-api-server 3
```

All units share the same key-encryption-key (managed by the charm leader as a
Juju secret), so secrets stored in the database remain readable across units.

## Vertical scaling

The API server is a JVM workload; the image targets up to 80% of the container's
memory for the heap. Give it room with constraints:

```bash
juju constraints dependency-track-api-server mem=8192M
# or at deploy time: --constraints "mem=8192M cores=4"
```

Upstream recommends a minimum of 2 GB / 2 cores and 8 GB / 4 cores for
production-sized portfolios.

## Database capacity

Scaling the API server increases load on PostgreSQL. Watch the connection-pool
metrics (the `DependencyTrackDatabasePoolSaturated` alert ships with the charm)
and scale or tune PostgreSQL accordingly. The pool size is tunable via
`extra-config` (`dt.datasource.pool.max-size`).

## Frontend

The frontend is stateless and can be scaled freely:

```bash
juju scale-application dependency-track-frontend 2
```
