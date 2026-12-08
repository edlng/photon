# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for how the live tests read their environment. These run without a cache."""

import pytest

from tests.integ.live_env import LiveConfigError, LiveSettings, load_live_settings

REQUIRED = {
    "ELASTICACHE_CACHE_HOST": "my-cache.serverless.use1.cache.amazonaws.com",
    "ELASTICACHE_CACHE_NAME": "my-cache",
}


def test_returns_none_when_unconfigured_and_not_required():
    assert load_live_settings({}, required=False) is None


def test_fails_naming_every_missing_variable_when_required():
    with pytest.raises(LiveConfigError) as error:
        load_live_settings({}, required=True)

    assert "ELASTICACHE_CACHE_HOST" in str(error.value)
    assert "ELASTICACHE_CACHE_NAME" in str(error.value)


def test_fails_naming_the_one_missing_variable_when_required():
    with pytest.raises(LiveConfigError) as error:
        load_live_settings({"ELASTICACHE_CACHE_HOST": "host"}, required=True)

    assert "ELASTICACHE_CACHE_NAME" in str(error.value)
    assert "ELASTICACHE_CACHE_HOST" not in str(error.value)


def test_a_partial_configuration_is_unconfigured_when_not_required():
    assert load_live_settings({"ELASTICACHE_CACHE_HOST": "host"}, required=False) is None


def test_applies_the_documented_defaults():
    settings = load_live_settings(REQUIRED, required=False)

    assert settings == LiveSettings(
        endpoint="my-cache.serverless.use1.cache.amazonaws.com:6379",
        cache_name="my-cache",
        user_id=None,
        ca_certs=None,
        table_name="ElastiCacheIntegrationsTestTable",
        region="us-east-1",
    )


def test_reads_every_override():
    settings = load_live_settings(
        {
            **REQUIRED,
            "ELASTICACHE_CACHE_PORT": "6380",
            "ELASTICACHE_CACHE_USER_ID": "other.iam-user",
            "ELASTICACHE_CA_CERT": "/tmp/ca.crt",
            "ELASTICACHE_TABLE_NAME": "OtherTable",
            "AWS_REGION": "eu-west-1",
        },
        required=False,
    )

    assert settings == LiveSettings(
        endpoint="my-cache.serverless.use1.cache.amazonaws.com:6380",
        cache_name="my-cache",
        user_id="other.iam-user",
        ca_certs="/tmp/ca.crt",
        table_name="OtherTable",
        region="eu-west-1",
    )


@pytest.mark.parametrize("port", ["0", "-1", "abc"])
def test_rejects_a_bad_port(port):
    with pytest.raises(LiveConfigError, match="ELASTICACHE_CACHE_PORT"):
        load_live_settings({**REQUIRED, "ELASTICACHE_CACHE_PORT": port}, required=False)
