# Dependency-Track API server image

The `dependency-track-api-server` charm runs the **upstream**
`dependencytrack/apiserver` OCI image, pinned to an explicit release
(`docker.io/dependencytrack/apiserver:5.0.1`) in the charm's `charmcraft.yaml`.

## Why the upstream image rather than a rock

The original intent was to build an Ubuntu-based rock for every component (as is
done for the [frontend](../dependency-track-frontend)). For the API server that
proved more costly than it is worth today, for two concrete reasons:

1. **No published JAR artifact.** Dependency-Track v5 does not publish the API
   server as a standalone JAR release asset — only as a container image. (The
   frontend, by contrast, publishes its built `dist` as `frontend-dist.zip`,
   which is why a clean frontend rock is straightforward.)
2. **Building from source is heavy.** Compiling the API server requires JDK 25
   (not in the Ubuntu 24.04 archive) and a full multi-module Maven build that
   also generates protobuf/buf stubs. Reproducing that inside rockcraft is
   fragile and slow, for little operational benefit over the official,
   security-maintained upstream image.

The upstream image is well-maintained, runs as a non-root user, and exposes a
clean health/metrics management port — everything the charm needs. The charm
reproduces the image's launch command in its Pebble layer (because Pebble
replaces the entrypoint) and supervises it.

## Revisiting this later

A from-source rock becomes attractive if upstream starts publishing the API
server JAR + libraries as release artifacts, or once JDK 25 is available in the
Ubuntu archive. At that point a rock would follow the same shape as the frontend
rock: an `ubuntu@24.04` base, a JRE, the application JARs, and a Pebble service
running the same command the charm sets today.

To change the image the charm deploys, edit `upstream-source` in
`../../charms/dependency-track-api-server/charmcraft.yaml`, or override it at
deploy time with `--resource api-server-image=<ref>`.
