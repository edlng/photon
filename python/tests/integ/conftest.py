# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Fixtures for the live tests.

The tests need AWS credentials, an ElastiCache Serverless cache with DynamoDB caching enabled,
and a DynamoDB table with a string key named "id". See live_env.py for the variables. Every test
in this package is marked `live`. The tests skip when the cache is not configured, except under
`-m live`, which fails instead. CI runs them only in live-ci.yml.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import boto3
import pytest

import aws_elasticache_integration_client
from tests.integ.live_env import LiveSettings, load_live_settings

INTEG_DIR = Path(__file__).parent
SEED_VISIBLE_TIMEOUT_S = 5


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # Runs before `-m` selection, so `-m live` and `-m "not live"` see the marker.
    for item in items:
        if INTEG_DIR in item.path.parents:
            item.add_marker(pytest.mark.live)


@pytest.fixture(scope="session")
def settings(request: pytest.FixtureRequest) -> LiveSettings:
    # `-m live` means the caller expects a cache, so a missing variable fails instead of skipping.
    loaded = load_live_settings(os.environ, required=request.config.getoption("-m") == "live")
    if loaded is None:
        pytest.skip("set ELASTICACHE_CACHE_HOST and ELASTICACHE_CACHE_NAME to run the live tests")
    return loaded


@pytest.fixture(scope="session")
def origin(settings: LiveSettings):
    """A plain DynamoDB client, for seeding and checking the table directly."""
    client = boto3.client("dynamodb", region_name=settings.region)
    yield client
    client.close()


@pytest.fixture(scope="session")
def cached(settings: LiveSettings):
    """A DynamoDB client with ElastiCache Integrations installed. Created once, since install connects."""
    client = boto3.client("dynamodb", region_name=settings.region)
    aws_elasticache_integration_client.install(
        client=client,
        endpoint=settings.endpoint,
        cache_name=settings.cache_name,
        user_id=settings.user_id,
        ca_certs=settings.ca_certs,
    )
    yield client
    client.close()


class Items:
    """Builds, seeds, and cleans up one test's items.

    Each test gets its own ID prefix, so its first read is a cache miss and concurrent runs
    against the shared table stay apart.
    """

    def __init__(self, origin, table: str) -> None:
        self.origin = origin
        self.table = table
        self.prefix = f"photon-live-{uuid.uuid4()}"
        self._ids: list[str] = []

    def new(self, suffix: str, **attributes: dict) -> dict:
        """Return an item that cleanup will delete, without writing it."""
        item_id = f"{self.prefix}-{suffix}"
        self._ids.append(item_id)
        return {
            "id": {"S": item_id},
            "name": {"S": "elasticache-integrations-widget"},
            "description": {"S": "e2e test item for ElastiCache Integrations caching"},
            **attributes,
        }

    def seed(self, suffix: str, **attributes: dict) -> dict:
        """Write an item straight to DynamoDB, wait until a normal read returns it, and return it.

        On a miss the cache reads DynamoDB without strong consistency, and such a read can miss an
        item written moments earlier. Inside the VPC this happened 4 times in 20 for a 380 KB item.
        """
        item = self.new(suffix, **attributes)
        self.origin.put_item(TableName=self.table, Item=item)
        deadline = time.monotonic() + SEED_VISIBLE_TIMEOUT_S
        while "Item" not in self.origin.get_item(**self.key(item)):
            if time.monotonic() > deadline:
                raise AssertionError(
                    f"DynamoDB did not return {item['id']['S']} within "
                    f"{SEED_VISIBLE_TIMEOUT_S} s of writing it"
                )
            time.sleep(0.01)
        return item

    def key(self, item: dict) -> dict:
        """The TableName and Key arguments for a GetItem or DeleteItem on `item`."""
        return {"TableName": self.table, "Key": {"id": item["id"]}}

    def stored(self, item: dict) -> dict | None:
        """The item as DynamoDB holds it now, read with strong consistency."""
        return self.origin.get_item(**self.key(item), ConsistentRead=True).get("Item")

    def delete_from_origin(self, item: dict) -> None:
        """Delete an item straight from DynamoDB, so only the cache still has it."""
        self.origin.delete_item(**self.key(item))
        assert self.stored(item) is None

    def cleanup(self) -> None:
        for item_id in self._ids:
            self.origin.delete_item(TableName=self.table, Key={"id": {"S": item_id}})


@pytest.fixture
def items(origin, settings: LiveSettings):
    factory = Items(origin, settings.table_name)
    yield factory
    factory.cleanup()
