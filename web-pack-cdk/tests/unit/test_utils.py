"""Tests for web_pack_cdk.utils — placeholder resolution utilities."""

import pytest
from aws_cdk import Aws

from web_pack_cdk.utils import (
    PLACEHOLDER_MAP,
    resolve_placeholders,
    resolve_value,
    strip_placeholders,
)


# ---------------------------------------------------------------
# resolve_placeholders
# ---------------------------------------------------------------

class TestResolvePlaceholders:
    """Tests for the recursive resolve_placeholders function."""

    def test_plain_string_unchanged(self):
        assert resolve_placeholders("hello-world") == "hello-world"

    def test_single_token_returns_raw_cdk_token(self):
        result = resolve_placeholders("{account_no}")
        assert str(result) == str(Aws.ACCOUNT_ID)

    def test_token_embedded_in_string(self):
        result = resolve_placeholders("bucket-{account_no}-suffix")
        assert Aws.ACCOUNT_ID in str(result)

    def test_multiple_tokens_in_string(self):
        result = resolve_placeholders("{account_no}-{account_region}")
        assert Aws.ACCOUNT_ID in str(result)
        assert Aws.REGION in str(result)

    def test_partition_token(self):
        result = resolve_placeholders("{account_partition}")
        assert str(result) == str(Aws.PARTITION)

    def test_dict_values_resolved(self):
        data = {"name": "bucket-{account_no}", "other": "plain"}
        result = resolve_placeholders(data)
        assert Aws.ACCOUNT_ID in str(result["name"])
        assert result["other"] == "plain"

    def test_list_items_resolved(self):
        data = ["arn:{account_partition}:s3", "plain"]
        result = resolve_placeholders(data)
        assert Aws.PARTITION in str(result[0])
        assert result[1] == "plain"

    def test_nested_structure(self):
        data = {"a": [{"b": "{account_region}"}]}
        result = resolve_placeholders(data)
        assert str(result["a"][0]["b"]) == str(Aws.REGION)

    def test_non_string_passthrough(self):
        assert resolve_placeholders(42) == 42
        assert resolve_placeholders(True) is True
        assert resolve_placeholders(None) is None

    def test_custom_placeholder_map(self):
        custom = {"{env}": "production"}
        assert resolve_placeholders("app-{env}", custom) == "app-production"

    def test_invalid_placeholder_map_raises(self):
        with pytest.raises(TypeError, match="placeholder_map must be a dict"):
            resolve_placeholders("test", "not-a-dict")

    def test_empty_string(self):
        assert resolve_placeholders("") == ""

    def test_no_matching_token(self):
        assert resolve_placeholders("{unknown}") == "{unknown}"


# ---------------------------------------------------------------
# resolve_value
# ---------------------------------------------------------------

class TestResolveValue:
    def test_resolves_string(self):
        result = resolve_value("bucket-{account_no}")
        assert Aws.ACCOUNT_ID in str(result)

    def test_non_string_raises(self):
        with pytest.raises(TypeError, match="value must be a str"):
            resolve_value(123)


# ---------------------------------------------------------------
# strip_placeholders
# ---------------------------------------------------------------

class TestStripPlaceholders:
    def test_strips_account_no(self):
        assert strip_placeholders("bucket-{account_no}") == "bucket"

    def test_strips_all_tokens(self):
        result = strip_placeholders("a-{account_no}-{account_region}-{account_partition}")
        assert result == "a"

    def test_plain_string_unchanged(self):
        assert strip_placeholders("my-bucket") == "my-bucket"

    def test_trailing_hyphens_removed(self):
        assert strip_placeholders("bucket-{account_no}-") == "bucket"

    def test_non_string_raises(self):
        with pytest.raises(TypeError, match="value must be a str"):
            strip_placeholders(42)
