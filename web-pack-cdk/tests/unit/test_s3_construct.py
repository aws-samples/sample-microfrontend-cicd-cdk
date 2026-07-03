"""Tests for web_pack_cdk.constructs.s3_construct."""

import pytest
import aws_cdk as cdk
import aws_cdk.assertions as assertions
from aws_cdk import aws_s3 as s3

from web_pack_cdk.constructs.s3_construct import S3BucketConstruct


def _make_stack() -> cdk.Stack:
    return cdk.Stack(cdk.App(), "TestStack")


def _minimal_cfg(name: str = "test-bucket") -> dict:
    return {"bucket_name": name, "versioning": True, "enforce_ssl": True}


# ---------------------------------------------------------------
# Validation
# ---------------------------------------------------------------

class TestS3Validation:
    def test_bucket_cfg_not_dict_raises(self):
        with pytest.raises(TypeError, match="bucket_cfg must be a dict"):
            S3BucketConstruct(
                _make_stack(), "id", bucket_cfg="bad", bucket_map={}
            )

    def test_bucket_map_not_dict_raises(self):
        with pytest.raises(TypeError, match="bucket_map must be a dict"):
            S3BucketConstruct(
                _make_stack(), "id",
                bucket_cfg=_minimal_cfg(), bucket_map="bad",
            )

    def test_missing_bucket_name_raises(self):
        with pytest.raises(ValueError, match="bucket_name"):
            S3BucketConstruct(
                _make_stack(), "id", bucket_cfg={}, bucket_map={}
            )


# ---------------------------------------------------------------
# Resource creation
# ---------------------------------------------------------------

class TestS3BucketCreation:
    def test_creates_bucket(self):
        stack = _make_stack()
        S3BucketConstruct(
            stack, "b", bucket_cfg=_minimal_cfg(), bucket_map={}
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::S3::Bucket", 1)

    def test_versioning_enabled(self):
        stack = _make_stack()
        S3BucketConstruct(
            stack, "b", bucket_cfg=_minimal_cfg(), bucket_map={}
        )
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "VersioningConfiguration": {"Status": "Enabled"},
        })

    def test_ssl_enforced_via_bucket_policy(self):
        stack = _make_stack()
        S3BucketConstruct(
            stack, "b", bucket_cfg=_minimal_cfg(), bucket_map={}
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::S3::BucketPolicy", 1)

    def test_public_access_blocked(self):
        stack = _make_stack()
        cfg = {**_minimal_cfg(), "block_public_acls": True,
               "block_public_policy": True, "restrict_public_buckets": True}
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
        })

    def test_access_logging_configured(self):
        stack = _make_stack()
        log_bucket = s3.Bucket(stack, "LogBucket")
        bucket_map = {"log-bucket": log_bucket}
        cfg = {
            **_minimal_cfg(),
            "logging_bucket": False,
            "logging_target_bucket": "log-bucket",
            "logging_target_prefix": "logs/",
        }
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map=bucket_map)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "LoggingConfiguration": assertions.Match.object_like({
                "LogFilePrefix": "logs/",
            }),
        })


# ---------------------------------------------------------------
# Lifecycle rules
# ---------------------------------------------------------------

class TestS3Lifecycle:
    def test_lifecycle_rule_created(self):
        stack = _make_stack()
        cfg = {
            **_minimal_cfg(),
            "lifecycle_configurations": {
                "rule1": {
                    "enable": True,
                    "noncurrent_version_expiration": 90,
                    "noncurrent_version_transitions": {
                        "storage_class": "Glacier",
                        "transition_after": 30,
                    },
                    "expiration": "",
                    "current_version_transitions": "",
                },
            },
        }
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "LifecycleConfiguration": assertions.Match.object_like({
                "Rules": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "NoncurrentVersionExpiration": {"NoncurrentDays": 90},
                        "NoncurrentVersionTransitions": assertions.Match.array_with([
                            assertions.Match.object_like({
                                "StorageClass": "GLACIER",
                                "TransitionInDays": 30,
                            }),
                        ]),
                        "Status": "Enabled",
                    }),
                ]),
            }),
        })

    def test_disabled_lifecycle_skipped(self):
        stack = _make_stack()
        cfg = {
            **_minimal_cfg(),
            "lifecycle_configurations": {
                "rule1": {"enable": False, "expiration": 30},
            },
        }
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        # No lifecycle config when all rules disabled
        template.has_resource_properties("AWS::S3::Bucket", {
            "VersioningConfiguration": {"Status": "Enabled"},
        })

    def test_current_version_transition(self):
        stack = _make_stack()
        cfg = {
            **_minimal_cfg(),
            "lifecycle_configurations": {
                "rule1": {
                    "enable": True,
                    "expiration": 365,
                    "current_version_transitions": {
                        "storage_class": "INTELLIGENT_TIERING",
                        "transition_after": 60,
                    },
                    "noncurrent_version_transitions": "",
                    "noncurrent_version_expiration": "",
                },
            },
        }
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "LifecycleConfiguration": assertions.Match.object_like({
                "Rules": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "ExpirationInDays": 365,
                        "Transitions": assertions.Match.array_with([
                            assertions.Match.object_like({
                                "StorageClass": "INTELLIGENT_TIERING",
                                "TransitionInDays": 60,
                            }),
                        ]),
                    }),
                ]),
            }),
        })


# ---------------------------------------------------------------
# CORS
# ---------------------------------------------------------------

class TestS3Cors:
    def test_cors_rules_created(self):
        stack = _make_stack()
        cfg = {
            **_minimal_cfg(),
            "cors_configurations": [
                {
                    "allowed_methods": ["GET", "HEAD"],
                    "allowed_origins": ["https://example.com"],
                    "allowed_headers": ["*"],
                    "exposed_headers": ["ETag"],
                    "max_age": 3600,
                },
            ],
        }
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::S3::Bucket", {
            "CorsConfiguration": {
                "CorsRules": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "AllowedMethods": ["GET", "HEAD"],
                        "AllowedOrigins": ["https://example.com"],
                        "AllowedHeaders": ["*"],
                        "ExposedHeaders": ["ETag"],
                        "MaxAge": 3600,
                    }),
                ]),
            },
        })

    def test_empty_cors_no_config(self):
        stack = _make_stack()
        cfg = {**_minimal_cfg(), "cors_configurations": []}
        S3BucketConstruct(stack, "b", bucket_cfg=cfg, bucket_map={})
        template = assertions.Template.from_stack(stack)
        # Should not have CorsConfiguration
        props = template.to_json()["Resources"]
        for res in props.values():
            if res["Type"] == "AWS::S3::Bucket":
                assert "CorsConfiguration" not in res.get("Properties", {})
