"""S3 bucket construct.

Provides :class:`S3BucketConstruct`, a single-responsibility CDK construct
that creates one S3 bucket from a configuration dictionary.  It handles
versioning, public-access blocking, SSL enforcement, lifecycle rules, and
server-access-log routing.

The ``bucket_name`` value in the config may contain placeholder tokens
(e.g. ``{account_no}``) which are resolved via :func:`~web_pack_cdk.utils.resolve_value`.
"""

from __future__ import annotations

from aws_cdk import Duration, RemovalPolicy, aws_iam as iam, aws_kms as kms, aws_s3 as s3
from constructs import Construct

from web_pack_cdk.utils import resolve_value


class S3BucketConstruct(Construct):
    """Create a single S3 bucket from a bucket configuration dictionary.

    After construction the created bucket is available as :attr:`bucket`.

    Parameters
    ----------
    scope:
        The parent CDK construct.
    construct_id:
        Logical ID for this construct within *scope*.
    bucket_cfg:
        Dictionary describing the bucket.  **Required keys:**

        * ``bucket_name`` (``str``) — the desired bucket name (may
          contain placeholder tokens).

        Optional keys: ``versioning``, ``block_public_acls``,
        ``block_public_policy``, ``restrict_public_buckets``,
        ``enforce_ssl``, ``logging_bucket``, ``logging_target_bucket``,
        ``logging_target_prefix``, ``lifecycle_configurations``,
        ``cors_configurations``, ``custom_policy``.
    encryption_key:
        Optional KMS key for bucket encryption.  When provided the
        bucket uses KMS encryption instead of S3-managed encryption.
    bucket_map:
        Lookup map of raw bucket names → already-created
        :class:`~aws_cdk.aws_s3.Bucket` objects.  Used to resolve
        ``logging_target_bucket`` references.

    Raises
    ------
    ValueError
        If *bucket_cfg* does not contain a ``bucket_name`` key.
    TypeError
        If *bucket_cfg* is not a ``dict`` or *bucket_map* is not a ``dict``.

    Attributes
    ----------
    bucket : aws_cdk.aws_s3.Bucket
        The created S3 bucket.
    """

    bucket: s3.Bucket

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        bucket_cfg: dict,
        bucket_map: dict[str, s3.Bucket],
        encryption_key: kms.IKey | None = None,
    ) -> None:
        if not isinstance(bucket_cfg, dict):
            raise TypeError(
                f"bucket_cfg must be a dict, got {type(bucket_cfg).__name__}"
            )
        if not isinstance(bucket_map, dict):
            raise TypeError(
                f"bucket_map must be a dict, got {type(bucket_map).__name__}"
            )
        if "bucket_name" not in bucket_cfg:
            raise ValueError("bucket_cfg must contain a 'bucket_name' key")

        super().__init__(scope, construct_id)

        lifecycle_rules = self._build_lifecycle_rules(
            bucket_cfg.get("lifecycle_configurations", {})
        )

        server_access_logs_bucket: s3.Bucket | None = None
        server_access_logs_prefix: str | None = None
        if not bucket_cfg.get("logging_bucket", False):
            log_target = bucket_cfg.get("logging_target_bucket")
            if log_target and log_target in bucket_map:
                server_access_logs_bucket = bucket_map[log_target]
                server_access_logs_prefix = bucket_cfg.get(
                    "logging_target_prefix", ""
                )

        # Determine encryption settings
        if encryption_key is not None:
            bucket_encryption = s3.BucketEncryption.KMS
            bucket_encryption_key = encryption_key
        else:
            bucket_encryption = s3.BucketEncryption.S3_MANAGED
            bucket_encryption_key = None

        # Logging buckets need ACLs enabled for CloudFront standard logging.
        # S3 defaults to BucketOwnerEnforced (ACLs disabled) since April 2023,
        # but CloudFront requires ACL-based write access to the log bucket.
        object_ownership: s3.ObjectOwnership | None = None
        if bucket_cfg.get("logging_bucket", False):
            object_ownership = s3.ObjectOwnership.BUCKET_OWNER_PREFERRED

        self.bucket = s3.Bucket(
            self,
            "Bucket",
            bucket_name=resolve_value(bucket_cfg["bucket_name"]),
            versioned=bucket_cfg.get("versioning", True),
            block_public_access=s3.BlockPublicAccess(
                block_public_acls=bucket_cfg.get("block_public_acls", True),
                block_public_policy=bucket_cfg.get("block_public_policy", True),
                ignore_public_acls=True,
                restrict_public_buckets=bucket_cfg.get(
                    "restrict_public_buckets", True
                ),
            ),
            enforce_ssl=bucket_cfg.get("enforce_ssl", True),
            encryption=bucket_encryption,
            encryption_key=bucket_encryption_key,
            object_ownership=object_ownership,
            removal_policy=RemovalPolicy.RETAIN,
            lifecycle_rules=lifecycle_rules if lifecycle_rules else None,
            server_access_logs_bucket=server_access_logs_bucket,
            server_access_logs_prefix=server_access_logs_prefix,
            cors=self._build_cors_rules(bucket_cfg.get("cors_configurations", [])),
        )

        # --- TLS 1.2 minimum enforcement ---
        self.bucket.add_to_resource_policy(
            iam.PolicyStatement(
                sid="DenyTLSLessThan1_2",
                effect=iam.Effect.DENY,
                principals=[iam.AnyPrincipal()],
                actions=["s3:*"],
                resources=[
                    self.bucket.bucket_arn,
                    f"{self.bucket.bucket_arn}/*",
                ],
                conditions={
                    "NumericLessThan": {"s3:TlsVersion": "1.2"},
                },
            )
        )

        # --- Custom bucket policy statements ---
        for stmt_cfg in bucket_cfg.get("custom_policy", []):
            effect = (
                iam.Effect.ALLOW
                if stmt_cfg.get("effect", "Deny") == "Allow"
                else iam.Effect.DENY
            )
            principals: list[iam.IPrincipal] = []
            for p in stmt_cfg.get("principals", []):
                if p == "*":
                    principals.append(iam.AnyPrincipal())
                else:
                    principals.append(iam.AccountPrincipal(p))
            resources = [
                r.replace("bucket_arn", self.bucket.bucket_arn)
                for r in stmt_cfg.get("resources", [])
            ]
            policy_stmt = iam.PolicyStatement(
                effect=effect,
                principals=principals,
                actions=stmt_cfg.get("actions", []),
                resources=resources,
            )
            conditions = stmt_cfg.get("conditions")
            if conditions and isinstance(conditions, dict):
                for operator, cond_map in conditions.items():
                    for key, value in cond_map.items():
                        policy_stmt.add_condition(operator, {key: value})
            self.bucket.add_to_resource_policy(policy_stmt)

    # ---------------------------------------------------------------
    # CORS helpers
    # ---------------------------------------------------------------

    @staticmethod
    def _build_cors_rules(
        cors_configs: list[dict],
    ) -> list[s3.CorsRule] | None:
        """Convert CORS configuration dicts into CDK CORS rules.

        Parameters
        ----------
        cors_configs:
            List of CORS rule definitions.  Each may contain:

            * ``allowed_methods`` (``list[str]``) — HTTP methods
              (``GET``, ``PUT``, ``POST``, ``DELETE``, ``HEAD``).
            * ``allowed_origins`` (``list[str]``) — e.g. ``["*"]`` or
              ``["https://example.com"]``.
            * ``allowed_headers`` (``list[str]``) — e.g. ``["*"]``.
            * ``exposed_headers`` (``list[str]``) — headers the browser
              can access.
            * ``max_age`` (``int``) — cache duration in seconds.
            * ``id`` (``str``) — optional rule identifier.

        Returns
        -------
        list[s3.CorsRule] | None
            A list of CORS rules, or ``None`` if *cors_configs* is empty.
        """
        if not cors_configs:
            return None

        http_method_map: dict[str, s3.HttpMethods] = {
            "GET": s3.HttpMethods.GET,
            "PUT": s3.HttpMethods.PUT,
            "POST": s3.HttpMethods.POST,
            "DELETE": s3.HttpMethods.DELETE,
            "HEAD": s3.HttpMethods.HEAD,
        }

        rules: list[s3.CorsRule] = []
        for cors in cors_configs:
            methods: list[s3.HttpMethods] = [
                http_method_map[m]
                for m in cors.get("allowed_methods", ["GET"])
                if m in http_method_map
            ]
            rules.append(
                s3.CorsRule(
                    allowed_methods=methods,
                    allowed_origins=cors.get("allowed_origins", ["*"]),
                    allowed_headers=cors.get("allowed_headers", None),
                    exposed_headers=cors.get("exposed_headers", None),
                    max_age=cors.get("max_age", None),
                    id=cors.get("id", None),
                )
            )
        return rules if rules else None

    # ---------------------------------------------------------------
    # Lifecycle helpers
    # ---------------------------------------------------------------

    def _build_lifecycle_rules(
        self, lc_configs: dict,
    ) -> list[s3.LifecycleRule]:
        """Convert lifecycle configuration dicts into CDK lifecycle rules.

        Parameters
        ----------
        lc_configs:
            Mapping of rule name → rule definition.  Each definition may
            contain ``enable``, ``expiration``,
            ``noncurrent_version_expiration``,
            ``noncurrent_version_transitions``, and
            ``current_version_transitions``.

        Returns
        -------
        list[s3.LifecycleRule]
            A (possibly empty) list of lifecycle rules.
        """
        rules: list[s3.LifecycleRule] = []
        for _name, lc in lc_configs.items():
            if not lc.get("enable", False):
                continue

            transitions: list[s3.Transition] = []
            nv_transitions: list[s3.NoncurrentVersionTransition] = []

            cv = lc.get("current_version_transitions")
            if cv and isinstance(cv, dict):
                transitions.append(
                    s3.Transition(
                        storage_class=self._storage_class(cv["storage_class"]),
                        transition_after=Duration.days(cv["transition_after"]),
                    )
                )

            ncv = lc.get("noncurrent_version_transitions")
            if ncv and isinstance(ncv, dict):
                nv_transitions.append(
                    s3.NoncurrentVersionTransition(
                        storage_class=self._storage_class(ncv["storage_class"]),
                        transition_after=Duration.days(ncv["transition_after"]),
                    )
                )

            expiration: Duration | None = None
            exp_val = lc.get("expiration")
            if exp_val and isinstance(exp_val, int):
                expiration = Duration.days(exp_val)

            noncurrent_version_expiration: Duration | None = None
            ncve = lc.get("noncurrent_version_expiration")
            if ncve and isinstance(ncve, int):
                noncurrent_version_expiration = Duration.days(ncve)

            rules.append(
                s3.LifecycleRule(
                    transitions=transitions if transitions else None,
                    noncurrent_version_transitions=(
                        nv_transitions if nv_transitions else None
                    ),
                    expiration=expiration,
                    noncurrent_version_expiration=noncurrent_version_expiration,
                )
            )
        return rules

    @staticmethod
    def _storage_class(name: str) -> s3.StorageClass:
        """Map a human-readable storage class name to a CDK enum value.

        Parameters
        ----------
        name:
            Case-sensitive storage class name (e.g. ``"Glacier"``).

        Returns
        -------
        s3.StorageClass
            The matching enum value, defaulting to ``GLACIER``.
        """
        mapping: dict[str, s3.StorageClass] = {
            "Glacier": s3.StorageClass.GLACIER,
            "GLACIER": s3.StorageClass.GLACIER,
            "DEEP_ARCHIVE": s3.StorageClass.DEEP_ARCHIVE,
            "INTELLIGENT_TIERING": s3.StorageClass.INTELLIGENT_TIERING,
            "INFREQUENT_ACCESS": s3.StorageClass.INFREQUENT_ACCESS,
            "ONE_ZONE_INFREQUENT_ACCESS": s3.StorageClass.ONE_ZONE_INFREQUENT_ACCESS,
            "GLACIER_INSTANT_RETRIEVAL": s3.StorageClass.GLACIER_INSTANT_RETRIEVAL,
        }
        return mapping.get(name, s3.StorageClass.GLACIER)
