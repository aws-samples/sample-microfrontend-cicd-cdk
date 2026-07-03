"""CloudFront distribution construct.

Provides :class:`CloudFrontConstruct`, a single-responsibility CDK construct
that creates one CloudFront distribution with Origin Access Control (OAC)
from a configuration dictionary.  It supports:

* Custom error responses (SPA routing)
* Managed and custom cache policies
* Viewer protocol policies
* Response headers policies (CORS headers, security headers, custom headers)
* Origin request policies
* Additional cache behaviors (path-pattern overrides)
* Access logging to S3
"""

from __future__ import annotations

from aws_cdk import (
    Duration,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_s3 as s3,
)
from constructs import Construct


class CloudFrontConstruct(Construct):
    """Create a CloudFront distribution with OAC from a config dictionary.

    After construction the distribution is available as :attr:`distribution`.

    Parameters
    ----------
    scope:
        The parent CDK construct.
    construct_id:
        Logical ID for this construct within *scope*.
    cf_cfg:
        Dictionary describing the distribution.  **Required keys:**

        * ``distribution_name`` (``str``)
        * ``origins`` (``list[dict]``) — at least one origin with an
          ``s3_bucket_ref`` key that matches a key in *bucket_map*.

        Optional keys: ``comment``, ``default_root_object``,
        ``price_class``, ``enabled``, ``http_version``,
        ``minimum_protocol_version``, ``default_cache_behavior``,
        ``custom_error_responses``, ``logging``,
        ``response_headers_policy``, ``additional_cache_behaviors``.
    bucket_map:
        Lookup map of raw bucket names → already-created
        :class:`~aws_cdk.aws_s3.Bucket` objects.

    Raises
    ------
    TypeError
        If *cf_cfg* or *bucket_map* is not a ``dict``.
    ValueError
        If *cf_cfg* is missing ``distribution_name``, has no ``origins``,
        or an origin references a bucket not present in *bucket_map*.

    Attributes
    ----------
    distribution : aws_cdk.aws_cloudfront.Distribution
        The created CloudFront distribution.
    """

    distribution: cloudfront.Distribution

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cf_cfg: dict,
        bucket_map: dict[str, s3.Bucket],
    ) -> None:
        if not isinstance(cf_cfg, dict):
            raise TypeError(f"cf_cfg must be a dict, got {type(cf_cfg).__name__}")
        if not isinstance(bucket_map, dict):
            raise TypeError(f"bucket_map must be a dict, got {type(bucket_map).__name__}")
        if "distribution_name" not in cf_cfg:
            raise ValueError("cf_cfg must contain a 'distribution_name' key")

        origin_cfgs: list[dict] = cf_cfg.get("origins", [])
        if not origin_cfgs:
            raise ValueError(f"CloudFront '{cf_cfg['distribution_name']}' has no origins")

        first_origin: dict = origin_cfgs[0]
        bucket_ref: str = first_origin.get("s3_bucket_ref", "")
        if bucket_ref not in bucket_map:
            raise ValueError(f"Origin s3_bucket_ref '{bucket_ref}' not found in bucket_map")

        super().__init__(scope, construct_id)

        origin_bucket: s3.Bucket = bucket_map[bucket_ref]

        # --- OAC (L1) ---
        oac_cfg: dict = first_origin.get("origin_access_control", {})
        cloudfront.CfnOriginAccessControl(
            self, "OAC",
            origin_access_control_config=cloudfront.CfnOriginAccessControl.OriginAccessControlConfigProperty(
                name=oac_cfg.get("name", f"{cf_cfg['distribution_name']}-oac"),
                description=oac_cfg.get("description", ""),
                origin_access_control_origin_type=oac_cfg.get("origin_type", "s3"),
                signing_behavior=oac_cfg.get("signing_behavior", "always"),
                signing_protocol=oac_cfg.get("signing_protocol", "sigv4"),
            ),
        )

        # --- Logging ---
        log_bucket: s3.Bucket | None = None
        log_prefix: str | None = None
        log_cfg: dict = cf_cfg.get("logging", {})
        if log_cfg.get("enabled"):
            log_bucket = bucket_map.get(log_cfg["bucket_ref"])
            log_prefix = log_cfg.get("prefix", "")

        # --- Default cache behavior ---
        cache_behavior: dict = cf_cfg.get("default_cache_behavior", {})
        cache_policy = self._cache_policy(cache_behavior.get("cache_policy", "CachingOptimized"))
        viewer_protocol = self._viewer_protocol(
            cache_behavior.get("viewer_protocol_policy", "redirect-to-https")
        )

        # --- Response headers policy ---
        response_headers_policy: cloudfront.ResponseHeadersPolicy | None = (
            self._build_response_headers_policy(cf_cfg.get("response_headers_policy"))
        )

        # --- Origin request policy ---
        origin_request_policy: cloudfront.OriginRequestPolicy | None = (
            self._origin_request_policy(cache_behavior.get("origin_request_policy"))
        )

        # --- Error responses ---
        error_responses: list[cloudfront.ErrorResponse] = [
            cloudfront.ErrorResponse(
                http_status=er["error_code"],
                response_http_status=er["response_code"],
                response_page_path=er["response_page_path"],
                ttl=Duration.seconds(er.get("error_caching_min_ttl", 300)),
            )
            for er in cf_cfg.get("custom_error_responses", [])
        ]

        # --- S3 origin ---
        s3_origin = origins.S3BucketOrigin.with_origin_access_control(
            origin_bucket,
            origin_path=first_origin.get("origin_path", "") or None,
            origin_id=first_origin.get("origin_id", None),
        )

        # --- Default behavior options ---
        default_opts: dict = dict(
            origin=s3_origin,
            viewer_protocol_policy=viewer_protocol,
            compress=cache_behavior.get("compress", True),
            cache_policy=cache_policy,
            allowed_methods=(
                cloudfront.AllowedMethods.ALLOW_GET_HEAD_OPTIONS
                if "OPTIONS" in cache_behavior.get("allowed_methods", [])
                else cloudfront.AllowedMethods.ALLOW_GET_HEAD
            ),
        )
        if response_headers_policy is not None:
            default_opts["response_headers_policy"] = response_headers_policy
        if origin_request_policy is not None:
            default_opts["origin_request_policy"] = origin_request_policy

        # --- Additional cache behaviors ---
        additional_behaviors: dict[str, cloudfront.BehaviorOptions] = {}
        for ab_cfg in cf_cfg.get("additional_cache_behaviors", []):
            additional_behaviors[ab_cfg["path_pattern"]] = self._build_additional_behavior(
                ab_cfg, s3_origin, response_headers_policy
            )

        self.distribution = cloudfront.Distribution(
            self, "Distribution",
            comment=cf_cfg.get("comment", ""),
            default_root_object=cf_cfg.get("default_root_object", "index.html"),
            price_class=self._price_class(cf_cfg.get("price_class", "PriceClass_100")),
            enabled=cf_cfg.get("enabled", True),
            http_version=(
                cloudfront.HttpVersion.HTTP2_AND_3
                if cf_cfg.get("http_version") == "http2and3"
                else cloudfront.HttpVersion.HTTP2
            ),
            minimum_protocol_version=cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
            default_behavior=cloudfront.BehaviorOptions(**default_opts),
            additional_behaviors=additional_behaviors if additional_behaviors else None,
            error_responses=error_responses if error_responses else None,
            enable_logging=log_bucket is not None,
            log_bucket=log_bucket,
            log_file_prefix=log_prefix,
        )

    # ---------------------------------------------------------------
    # Response headers policy builder
    # ---------------------------------------------------------------

    def _build_response_headers_policy(
        self, policy_cfg: dict | None,
    ) -> cloudfront.ResponseHeadersPolicy | None:
        """Build a custom response headers policy from config.

        Supports CORS headers, security headers, and custom headers.

        Parameters
        ----------
        policy_cfg:
            Dictionary with optional keys ``cors``, ``security_headers``,
            ``custom_headers``, and ``name``.  Returns ``None`` when
            *policy_cfg* is ``None`` or empty.

        Returns
        -------
        cloudfront.ResponseHeadersPolicy | None
        """
        if not policy_cfg:
            return None

        cors_behavior: cloudfront.ResponseHeadersCorsBehavior | None = None
        cors_cfg: dict | None = policy_cfg.get("cors")
        if cors_cfg:
            cors_behavior = cloudfront.ResponseHeadersCorsBehavior(
                access_control_allow_origins=cors_cfg.get("allow_origins", ["*"]),
                access_control_allow_headers=cors_cfg.get("allow_headers", ["*"]),
                access_control_allow_methods=cors_cfg.get("allow_methods", ["GET", "HEAD"]),
                access_control_expose_headers=cors_cfg.get("expose_headers", []),
                access_control_allow_credentials=cors_cfg.get("allow_credentials", False),
                access_control_max_age=Duration.seconds(cors_cfg["max_age"]) if cors_cfg.get("max_age") else None,
                origin_override=cors_cfg.get("origin_override", True),
            )

        security_cfg: dict | None = policy_cfg.get("security_headers")
        security_behavior: cloudfront.ResponseSecurityHeadersBehavior | None = None
        if security_cfg:
            security_behavior = cloudfront.ResponseSecurityHeadersBehavior(
                content_security_policy=cloudfront.ResponseHeadersContentSecurityPolicy(
                    content_security_policy=security_cfg["content_security_policy"],
                    override=security_cfg.get("content_security_policy_override", True),
                ) if security_cfg.get("content_security_policy") else None,
                content_type_options=cloudfront.ResponseHeadersContentTypeOptions(
                    override=security_cfg.get("content_type_options_override", True),
                ) if security_cfg.get("content_type_options", False) else None,
                frame_options=cloudfront.ResponseHeadersFrameOptions(
                    frame_option=cloudfront.HeadersFrameOption.DENY
                    if security_cfg.get("frame_options") == "DENY"
                    else cloudfront.HeadersFrameOption.SAMEORIGIN,
                    override=security_cfg.get("frame_options_override", True),
                ) if security_cfg.get("frame_options") else None,
                referrer_policy=cloudfront.ResponseHeadersReferrerPolicy(
                    referrer_policy=self._referrer_policy(security_cfg.get("referrer_policy", "")),
                    override=security_cfg.get("referrer_policy_override", True),
                ) if security_cfg.get("referrer_policy") else None,
                strict_transport_security=cloudfront.ResponseHeadersStrictTransportSecurity(
                    access_control_max_age=Duration.seconds(
                        security_cfg.get("strict_transport_security_max_age", 31536000)
                    ),
                    include_subdomains=security_cfg.get("strict_transport_security_include_subdomains", True),
                    preload=security_cfg.get("strict_transport_security_preload", True),
                    override=security_cfg.get("strict_transport_security_override", True),
                ) if security_cfg.get("strict_transport_security", False) else None,
                xss_protection=cloudfront.ResponseHeadersXSSProtection(
                    protection=True,
                    mode_block=True,
                    override=security_cfg.get("xss_protection_override", True),
                ) if security_cfg.get("xss_protection", False) else None,
            )

        custom_headers: list[cloudfront.ResponseCustomHeader] = []
        for ch in policy_cfg.get("custom_headers", []):
            custom_headers.append(
                cloudfront.ResponseCustomHeader(
                    header=ch["header"],
                    value=ch["value"],
                    override=ch.get("override", True),
                )
            )

        return cloudfront.ResponseHeadersPolicy(
            self, "ResponseHeadersPolicy",
            response_headers_policy_name=policy_cfg.get("name", None),
            cors_behavior=cors_behavior,
            security_headers_behavior=security_behavior,
            custom_headers_behavior=cloudfront.ResponseCustomHeadersBehavior(
                custom_headers=custom_headers
            ) if custom_headers else None,
        )

    # ---------------------------------------------------------------
    # Additional cache behavior builder
    # ---------------------------------------------------------------

    def _build_additional_behavior(
        self,
        ab_cfg: dict,
        origin: origins.S3BucketOrigin,
        response_headers_policy: cloudfront.ResponseHeadersPolicy | None,
    ) -> cloudfront.BehaviorOptions:
        """Build a :class:`cloudfront.BehaviorOptions` for a path pattern.

        Parameters
        ----------
        ab_cfg:
            Dictionary with ``path_pattern`` and optional
            ``viewer_protocol_policy``, ``cache_policy``, ``compress``,
            ``allowed_methods``.
        origin:
            The S3 origin to use.
        response_headers_policy:
            Optional policy to attach.

        Returns
        -------
        cloudfront.BehaviorOptions
        """
        opts: dict = dict(
            origin=origin,
            viewer_protocol_policy=self._viewer_protocol(
                ab_cfg.get("viewer_protocol_policy", "redirect-to-https")
            ),
            compress=ab_cfg.get("compress", True),
            cache_policy=self._cache_policy(ab_cfg.get("cache_policy", "CachingOptimized")),
            allowed_methods=(
                cloudfront.AllowedMethods.ALLOW_GET_HEAD_OPTIONS
                if "OPTIONS" in ab_cfg.get("allowed_methods", [])
                else cloudfront.AllowedMethods.ALLOW_GET_HEAD
            ),
        )
        if response_headers_policy is not None:
            opts["response_headers_policy"] = response_headers_policy
        return cloudfront.BehaviorOptions(**opts)

    # ---------------------------------------------------------------
    # Static mapping helpers
    # ---------------------------------------------------------------

    @staticmethod
    def _price_class(name: str) -> cloudfront.PriceClass:
        """Map a config string to a :class:`cloudfront.PriceClass` enum."""
        return {
            "PriceClass_100": cloudfront.PriceClass.PRICE_CLASS_100,
            "PriceClass_200": cloudfront.PriceClass.PRICE_CLASS_200,
            "PriceClass_All": cloudfront.PriceClass.PRICE_CLASS_ALL,
        }.get(name, cloudfront.PriceClass.PRICE_CLASS_100)

    @staticmethod
    def _cache_policy(name: str) -> cloudfront.CachePolicy:
        """Map a config string to a managed :class:`cloudfront.CachePolicy`."""
        return {
            "CachingOptimized": cloudfront.CachePolicy.CACHING_OPTIMIZED,
            "CachingDisabled": cloudfront.CachePolicy.CACHING_DISABLED,
        }.get(name, cloudfront.CachePolicy.CACHING_OPTIMIZED)

    @staticmethod
    def _viewer_protocol(name: str) -> cloudfront.ViewerProtocolPolicy:
        """Map a config string to a :class:`cloudfront.ViewerProtocolPolicy`."""
        return {
            "redirect-to-https": cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            "https-only": cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
            "allow-all": cloudfront.ViewerProtocolPolicy.ALLOW_ALL,
        }.get(name, cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS)

    @staticmethod
    def _origin_request_policy(
        name: str | None,
    ) -> cloudfront.OriginRequestPolicy | None:
        """Map a config string to a managed :class:`cloudfront.OriginRequestPolicy`.

        Parameters
        ----------
        name:
            One of ``AllViewer``, ``AllViewerExceptHostHeader``,
            ``CORS-S3Origin``, ``CORS-CustomOrigin``, ``UserAgentRefererHeaders``.

        Returns
        -------
        cloudfront.OriginRequestPolicy | None
        """
        if not name:
            return None
        return {
            "AllViewer": cloudfront.OriginRequestPolicy.ALL_VIEWER,
            "AllViewerExceptHostHeader": cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
            "CORS-S3Origin": cloudfront.OriginRequestPolicy.CORS_S3_ORIGIN,
            "CORS-CustomOrigin": cloudfront.OriginRequestPolicy.CORS_CUSTOM_ORIGIN,
            "UserAgentRefererHeaders": cloudfront.OriginRequestPolicy.USER_AGENT_REFERER_HEADERS,
        }.get(name)

    @staticmethod
    def _referrer_policy(name: str) -> cloudfront.HeadersReferrerPolicy:
        """Map a referrer policy string to a CDK enum."""
        return {
            "no-referrer": cloudfront.HeadersReferrerPolicy.NO_REFERRER,
            "no-referrer-when-downgrade": cloudfront.HeadersReferrerPolicy.NO_REFERRER_WHEN_DOWNGRADE,
            "origin": cloudfront.HeadersReferrerPolicy.ORIGIN,
            "origin-when-cross-origin": cloudfront.HeadersReferrerPolicy.ORIGIN_WHEN_CROSS_ORIGIN,
            "same-origin": cloudfront.HeadersReferrerPolicy.SAME_ORIGIN,
            "strict-origin": cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN,
            "strict-origin-when-cross-origin": cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN,
            "unsafe-url": cloudfront.HeadersReferrerPolicy.UNSAFE_URL,
        }.get(name, cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN)
