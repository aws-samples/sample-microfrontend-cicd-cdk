"""Tests for web_pack_cdk.constructs.cloudfront_construct."""

import pytest
import aws_cdk as cdk
import aws_cdk.assertions as assertions
from aws_cdk import aws_s3 as s3

from web_pack_cdk.constructs.cloudfront_construct import CloudFrontConstruct


def _make_stack_and_bucket():
    stack = cdk.Stack(cdk.App(), "TestStack")
    bucket = s3.Bucket(stack, "WebBucket")
    return stack, {"web-bucket": bucket}


def _minimal_cf_cfg() -> dict:
    return {
        "distribution_name": "test-cf",
        "origins": [{"s3_bucket_ref": "web-bucket", "origin_id": "s3"}],
    }


# ---------------------------------------------------------------
# Validation
# ---------------------------------------------------------------

class TestCloudFrontValidation:
    def test_cf_cfg_not_dict_raises(self):
        stack, bm = _make_stack_and_bucket()
        with pytest.raises(TypeError, match="cf_cfg must be a dict"):
            CloudFrontConstruct(stack, "id", cf_cfg="bad", bucket_map=bm)

    def test_bucket_map_not_dict_raises(self):
        stack, _ = _make_stack_and_bucket()
        with pytest.raises(TypeError, match="bucket_map must be a dict"):
            CloudFrontConstruct(
                stack, "id", cf_cfg=_minimal_cf_cfg(), bucket_map="bad"
            )

    def test_missing_distribution_name_raises(self):
        stack, bm = _make_stack_and_bucket()
        with pytest.raises(ValueError, match="distribution_name"):
            CloudFrontConstruct(stack, "id", cf_cfg={}, bucket_map=bm)

    def test_no_origins_raises(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {"distribution_name": "test", "origins": []}
        with pytest.raises(ValueError, match="has no origins"):
            CloudFrontConstruct(stack, "id", cf_cfg=cfg, bucket_map=bm)

    def test_missing_bucket_ref_raises(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            "distribution_name": "test",
            "origins": [{"s3_bucket_ref": "nonexistent"}],
        }
        with pytest.raises(ValueError, match="not found in bucket_map"):
            CloudFrontConstruct(stack, "id", cf_cfg=cfg, bucket_map=bm)


# ---------------------------------------------------------------
# Resource creation
# ---------------------------------------------------------------

class TestCloudFrontCreation:
    def test_creates_distribution(self):
        stack, bm = _make_stack_and_bucket()
        CloudFrontConstruct(
            stack, "cf", cf_cfg=_minimal_cf_cfg(), bucket_map=bm
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CloudFront::Distribution", 1)

    def test_creates_oac(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "origins": [{
                "s3_bucket_ref": "web-bucket",
                "origin_id": "s3",
                "origin_access_control": {
                    "name": "test-oac",
                    "description": "Test OAC",
                    "origin_type": "s3",
                    "signing_behavior": "always",
                    "signing_protocol": "sigv4",
                },
            }],
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties(
            "AWS::CloudFront::OriginAccessControl",
            {"OriginAccessControlConfig": assertions.Match.object_like({
                "Name": "test-oac",
                "OriginAccessControlOriginType": "s3",
                "SigningBehavior": "always",
                "SigningProtocol": "sigv4",
            })},
        )

    def test_custom_error_responses(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "custom_error_responses": [
                {"error_code": 403, "response_code": 200,
                 "response_page_path": "/index.html",
                 "error_caching_min_ttl": 300},
            ],
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CloudFront::Distribution", {
            "DistributionConfig": assertions.Match.object_like({
                "CustomErrorResponses": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "ErrorCode": 403,
                        "ResponseCode": 200,
                        "ResponsePagePath": "/index.html",
                    }),
                ]),
            }),
        })

    def test_http2_and_3(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {**_minimal_cf_cfg(), "http_version": "http2and3"}
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CloudFront::Distribution", {
            "DistributionConfig": assertions.Match.object_like({
                "HttpVersion": "http2and3",
            }),
        })

    def test_http2_default(self):
        stack, bm = _make_stack_and_bucket()
        CloudFrontConstruct(
            stack, "cf", cf_cfg=_minimal_cf_cfg(), bucket_map=bm
        )
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CloudFront::Distribution", {
            "DistributionConfig": assertions.Match.object_like({
                "HttpVersion": "http2",
            }),
        })

    def test_logging_enabled(self):
        stack = cdk.Stack(cdk.App(), "TestStack")
        log_bucket = s3.Bucket(stack, "LogBucket")
        web_bucket = s3.Bucket(stack, "WebBucket")
        bm = {"web-bucket": web_bucket, "log-bucket": log_bucket}
        cfg = {
            **_minimal_cf_cfg(),
            "logging": {
                "enabled": True,
                "bucket_ref": "log-bucket",
                "prefix": "cf-logs/",
            },
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CloudFront::Distribution", {
            "DistributionConfig": assertions.Match.object_like({
                "Logging": assertions.Match.object_like({
                    "Prefix": "cf-logs/",
                }),
            }),
        })


# ---------------------------------------------------------------
# Response headers policy
# ---------------------------------------------------------------

class TestResponseHeadersPolicy:
    def test_cors_policy_created(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "response_headers_policy": {
                "name": "test-policy",
                "cors": {
                    "allow_origins": ["https://example.com"],
                    "allow_headers": ["Authorization"],
                    "allow_methods": ["GET"],
                    "allow_credentials": False,
                    "max_age": 600,
                    "origin_override": True,
                },
            },
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.resource_count_is(
            "AWS::CloudFront::ResponseHeadersPolicy", 1
        )

    def test_security_headers_created(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "response_headers_policy": {
                "security_headers": {
                    "content_type_options": True,
                    "frame_options": "DENY",
                    "referrer_policy": "strict-origin",
                    "strict_transport_security": True,
                    "xss_protection": True,
                },
            },
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.resource_count_is(
            "AWS::CloudFront::ResponseHeadersPolicy", 1
        )
        template.has_resource_properties(
            "AWS::CloudFront::ResponseHeadersPolicy",
            {"ResponseHeadersPolicyConfig": assertions.Match.object_like({
                "SecurityHeadersConfig": assertions.Match.object_like({
                    "ContentTypeOptions": {"Override": True},
                    "FrameOptions": {"FrameOption": "DENY", "Override": True},
                    "XSSProtection": {"ModeBlock": True, "Override": True, "Protection": True},
                }),
            })},
        )

    def test_custom_headers_created(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "response_headers_policy": {
                "custom_headers": [
                    {"header": "X-Custom", "value": "test", "override": True},
                ],
            },
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.resource_count_is(
            "AWS::CloudFront::ResponseHeadersPolicy", 1
        )

    def test_no_policy_when_not_configured(self):
        stack, bm = _make_stack_and_bucket()
        CloudFrontConstruct(
            stack, "cf", cf_cfg=_minimal_cf_cfg(), bucket_map=bm
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is(
            "AWS::CloudFront::ResponseHeadersPolicy", 0
        )


# ---------------------------------------------------------------
# Additional cache behaviors
# ---------------------------------------------------------------

class TestAdditionalBehaviors:
    def test_additional_behavior_path_pattern(self):
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "additional_cache_behaviors": [
                {
                    "path_pattern": "/api/*",
                    "cache_policy": "CachingDisabled",
                    "viewer_protocol_policy": "https-only",
                    "allowed_methods": ["GET", "HEAD", "OPTIONS"],
                },
            ],
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CloudFront::Distribution", {
            "DistributionConfig": assertions.Match.object_like({
                "CacheBehaviors": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "PathPattern": "/api/*",
                        "ViewerProtocolPolicy": "https-only",
                    }),
                ]),
            }),
        })


# ---------------------------------------------------------------
# Static helpers
# ---------------------------------------------------------------

class TestStaticHelpers:
    def test_price_class_mapping(self):
        from aws_cdk import aws_cloudfront as cf
        assert CloudFrontConstruct._price_class("PriceClass_All") == cf.PriceClass.PRICE_CLASS_ALL
        assert CloudFrontConstruct._price_class("unknown") == cf.PriceClass.PRICE_CLASS_100

    def test_cache_policy_mapping(self):
        from aws_cdk import aws_cloudfront as cf
        # JSII proxies don't support == comparison; compare cache_policy_id
        result = CloudFrontConstruct._cache_policy("CachingDisabled")
        assert result.cache_policy_id == cf.CachePolicy.CACHING_DISABLED.cache_policy_id
        default = CloudFrontConstruct._cache_policy("unknown")
        assert default.cache_policy_id == cf.CachePolicy.CACHING_OPTIMIZED.cache_policy_id

    def test_viewer_protocol_mapping(self):
        from aws_cdk import aws_cloudfront as cf
        assert CloudFrontConstruct._viewer_protocol("https-only") == cf.ViewerProtocolPolicy.HTTPS_ONLY
        assert CloudFrontConstruct._viewer_protocol("unknown") == cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS

    def test_origin_request_policy_mapping(self):
        from aws_cdk import aws_cloudfront as cf
        result = CloudFrontConstruct._origin_request_policy("CORS-S3Origin")
        assert result.origin_request_policy_id == cf.OriginRequestPolicy.CORS_S3_ORIGIN.origin_request_policy_id
        assert CloudFrontConstruct._origin_request_policy(None) is None
        assert CloudFrontConstruct._origin_request_policy("") is None

    def test_referrer_policy_mapping(self):
        from aws_cdk import aws_cloudfront as cf
        assert CloudFrontConstruct._referrer_policy("no-referrer") == cf.HeadersReferrerPolicy.NO_REFERRER
        assert CloudFrontConstruct._referrer_policy("unknown") == cf.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN

    def test_frame_options_sameorigin(self):
        """SAMEORIGIN when frame_options is not DENY."""
        stack, bm = _make_stack_and_bucket()
        cfg = {
            **_minimal_cf_cfg(),
            "response_headers_policy": {
                "security_headers": {"frame_options": "SAMEORIGIN"},
            },
        }
        CloudFrontConstruct(stack, "cf", cf_cfg=cfg, bucket_map=bm)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties(
            "AWS::CloudFront::ResponseHeadersPolicy",
            {"ResponseHeadersPolicyConfig": assertions.Match.object_like({
                "SecurityHeadersConfig": assertions.Match.object_like({
                    "FrameOptions": {"FrameOption": "SAMEORIGIN"},
                }),
            })},
        )
