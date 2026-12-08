# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Read the environment for the live tests in this package.

The variable names match .env.example. A run that selects the live tests with `-m live` expects
a cache, so a missing variable fails it instead of skipping every test. This is the same rule as
the cluster skip guard in valkey-glide, which fails a session that skipped tests for lack of an
endpoint it was told to expect.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

REQUIRED = ("ELASTICACHE_CACHE_HOST", "ELASTICACHE_CACHE_NAME")


class LiveConfigError(Exception):
    """The live test environment is incomplete or invalid."""


@dataclass(frozen=True)
class LiveSettings:
    endpoint: str
    cache_name: str
    user_id: str | None
    ca_certs: str | None
    table_name: str
    region: str


def load_live_settings(environ: Mapping[str, str], required: bool) -> LiveSettings | None:
    """Return the settings, or None when the live tests should skip.

    Raises LiveConfigError when `required` is true and a variable is missing, or when the port
    is not a positive integer.
    """
    missing = [name for name in REQUIRED if not environ.get(name)]
    if missing:
        if required:
            raise LiveConfigError(f"live tests selected but {', '.join(missing)} not set")
        return None

    raw_port = environ.get("ELASTICACHE_CACHE_PORT") or "6379"
    try:
        port = int(raw_port)
    except ValueError:
        port = 0
    if port <= 0:
        raise LiveConfigError(f"ELASTICACHE_CACHE_PORT must be a positive integer, got {raw_port}")

    return LiveSettings(
        endpoint=f"{environ['ELASTICACHE_CACHE_HOST']}:{port}",
        cache_name=environ["ELASTICACHE_CACHE_NAME"],
        user_id=environ.get("ELASTICACHE_CACHE_USER_ID") or None,
        ca_certs=environ.get("ELASTICACHE_CA_CERT") or None,
        table_name=environ.get("ELASTICACHE_TABLE_NAME") or "ElastiCacheIntegrationsTestTable",
        region=environ.get("AWS_REGION") or "us-east-1",
    )
