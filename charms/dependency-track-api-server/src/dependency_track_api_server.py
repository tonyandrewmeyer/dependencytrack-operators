# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Workload logic for the Dependency-Track API server.

This module holds pure, charm-independent logic for operating the Dependency-Track
API server workload: translating configuration into the environment variables and
files the workload expects, and building the Pebble layer that runs it. Keeping it
free of charming concerns makes it straightforward to unit test.

Reference for the configuration properties:
https://docs.dependencytrack.org/ and the annotated `application.properties` in the
upstream repository. Properties are mapped to environment variables by upper-casing
them and replacing ``.`` and ``-`` with ``_`` (e.g. ``dt.datasource.url`` becomes
``DT_DATASOURCE_URL``).
"""

from __future__ import annotations

import json
from typing import cast

import ops

# The container path where the workload's JAR and libraries live (set by the
# upstream image). The Pebble service runs from here so the relative classpath
# resolves.
APP_DIR = "/opt/owasp/dependency-track"

# The persistent data directory (a Juju storage mount). Holds the 'local' file
# store and the rendered logback configuration.
DATA_DIR = "/data"
LOGBACK_PATH = f"{DATA_DIR}/logback.xml"

# Name of the Pebble service and the workload container. The container name
# avoids a dash so that Pebble check events (e.g. pebble_check_recovered) work
# under ops testing, whose event-name normalisation otherwise mismatches a
# hyphenated container name.
SERVICE_NAME = "api-server"
CONTAINER_NAME = "apiserver"

# The application (REST/UI) port and the separate management port that exposes
# health and Prometheus metrics endpoints independently of the application.
APP_PORT = 8080
MANAGEMENT_PORT = 9000

# Health and version endpoints.
HEALTH_URL = f"http://localhost:{MANAGEMENT_PORT}/health"
METRICS_PATH = "/metrics"
VERSION_URL = f"http://localhost:{APP_PORT}/api/version"

# Valid log levels, ordered from most to least verbose.
LOG_LEVELS = ("TRACE", "DEBUG", "INFO", "WARN", "ERROR")

# The console log pattern used by upstream; kept identical so log output (and any
# downstream parsing) is unchanged when the charm renders its own logback config.
_LOGBACK_PATTERN = "%date %level [%logger{0}] %msg%replace( [%mdc{}]){' \\[\\]', ''}%n"  # noqa: E501


def property_to_env(prop: str) -> str:
    """Convert a Dependency-Track property name to its environment variable.

    For example ``dt.datasource.url`` -> ``DT_DATASOURCE_URL`` and
    ``dt.oidc.client-id`` -> ``DT_OIDC_CLIENT_ID``.
    """
    return prop.strip().upper().replace(".", "_").replace("-", "_")


def parse_extra_properties(text: str) -> dict[str, str]:
    """Parse free-form ``dt.key=value`` lines into environment variables.

    Blank lines and ``#`` comments are ignored. Invalid lines (without ``=``) are
    skipped rather than raising, so a single typo cannot wedge the charm.
    """
    env: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            env[property_to_env(key)] = value.strip()
    return env


def render_logback(level: str) -> str:
    """Render a logback configuration that applies ``level`` to the app loggers.

    The appender and pattern mirror the upstream default so the on-the-wire log
    format (and therefore downstream parsing in Loki) is unchanged; only the
    levels of the ``alpine`` and ``org.dependencytrack`` loggers are adjusted.
    """
    level = level.upper()
    if level not in LOG_LEVELS:
        level = "INFO"
    return f"""\
<?xml version="1.0" encoding="UTF-8"?>
<configuration scan="true">
    <statusListener class="ch.qos.logback.core.status.NopStatusListener"/>

    <appender name="STDOUT" class="ch.qos.logback.core.ConsoleAppender">
        <encoder>
            <pattern>{_LOGBACK_PATTERN}</pattern>
        </encoder>
    </appender>

    <logger name="alpine" level="{level}" additivity="false">
        <appender-ref ref="STDOUT" />
    </logger>

    <logger name="org.dependencytrack" level="{level}" additivity="false">
        <appender-ref ref="STDOUT" />
    </logger>

    <logger name="org.eclipse.jetty" level="INFO" additivity="false">
        <appender-ref ref="STDOUT" />
    </logger>

    <root level="WARN">
        <appender-ref ref="STDOUT" />
    </root>
</configuration>
"""


def parse_version(version_json: str) -> str | None:
    """Extract the workload version from the ``/api/version`` response body."""
    try:
        data = json.loads(version_json)
    except (json.JSONDecodeError, TypeError):
        return None
    version = data.get("version") if isinstance(data, dict) else None
    return str(version) if version else None


def pebble_command() -> str:
    """Build the command that launches the API server.

    The upstream image runs the workload via its entrypoint; because Pebble
    replaces the entrypoint, the charm reproduces the launch command here. It is
    run through ``/bin/sh`` so that the JVM option environment variables defined
    by the image (``JAVA_OPTIONS``, ``CONTEXT``) are expanded at runtime.
    ``EXTRA_JAVA_OPTIONS`` is supplied by the charm via the service environment.
    """
    return (
        "/bin/sh -c 'exec java $JAVA_OPTIONS $EXTRA_JAVA_OPTIONS "
        "--add-opens java.base/java.util.concurrent=ALL-UNNAMED "
        "--enable-native-access=ALL-UNNAMED "
        "--sun-misc-unsafe-memory-access=allow "
        "-Djdk.http.auth.tunneling.disabledSchemes= "
        '-cp "dependency-track-apiserver.jar:lib/*" '
        "org.dependencytrack.Application -context $CONTEXT'"
    )


def pebble_layer(environment: dict[str, str]) -> ops.pebble.LayerDict:
    """Build the Pebble layer that runs and supervises the API server."""
    layer = {
        "summary": "Dependency-Track API server",
        "description": "The Dependency-Track REST API and analysis engine.",
        "services": {
            SERVICE_NAME: {
                "override": "replace",
                "summary": "Dependency-Track API server",
                "command": pebble_command(),
                "working-dir": APP_DIR,
                "startup": "enabled",
                "environment": environment,
                # If the readiness check fails for long enough, restart the
                # service; a wedged JVM is better off being recycled.
                "on-check-failure": {"online": "restart"},
            }
        },
        "checks": {
            "online": {
                "override": "replace",
                "level": "ready",
                "startup": "enabled",
                # The management health endpoint reports UP only once the
                # database is reachable and migrations have completed, which is
                # exactly the definition of "ready" for this workload.
                "period": "30s",
                "timeout": "5s",
                "threshold": 3,
                "http": {"url": HEALTH_URL},
            }
        },
    }
    return cast("ops.pebble.LayerDict", layer)
