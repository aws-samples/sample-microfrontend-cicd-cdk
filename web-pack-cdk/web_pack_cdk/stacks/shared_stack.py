"""Shared infrastructure stack — S3 buckets and CloudFront distributions.

These resources are common across all frontend microservices and are
created once.  Other stacks receive references to the created buckets
and distributions via the public :attr:`bucket_map` and
:attr:`distribution_map` attributes.

Deployment order within the stack:

1. S3 buckets (logging bucket first so the web bucket can reference it
   for server-access-log routing).
2. CloudFront distributions (with Origin Access Control pointing to the
   web bucket).
"""

from __future__ import annotations

from aws_cdk import Aws, Stack, aws_cloudfront as cloudfront, aws_codecommit as codecommit, aws_iam as iam, aws_kms as kms, aws_s3 as s3
import cdk_nag
from constructs import Construct

from web_pack_cdk.constructs.cloudfront_construct import CloudFrontConstruct
from web_pack_cdk.constructs.s3_construct import S3BucketConstruct
from web_pack_cdk.utils import strip_placeholders


class SharedInfraStack(Stack):
    """Create shared S3 buckets and CloudFront distributions.

    Parameters
    ----------
    scope:
        The parent CDK app or stage.
    construct_id:
        Logical stack ID (e.g. ``"dev-shared-infra"``).
    shared_cfg:
        The ``shared_infrastructure`` section of the environment config
        JSON.  Expected keys:

        * ``bucket_configurations`` (``list[dict]``)
        * ``cloudfront_configurations`` (``list[dict]``)
    **kwargs:
        Forwarded to :class:`aws_cdk.Stack` (e.g. ``env``).

    Raises
    ------
    TypeError
        If *shared_cfg* is not a ``dict``.

    Attributes
    ----------
    bucket_map : dict[str, aws_cdk.aws_s3.Bucket]
        Mapping of raw config bucket names (with placeholder tokens) to
        the created :class:`~aws_cdk.aws_s3.Bucket` objects.  Passed to
        :class:`~web_pack_cdk.stacks.microservice_stack.FrontendMicroserviceStack`
        for cross-stack references.
    distribution_map : dict[str, aws_cdk.aws_cloudfront.Distribution]
        Mapping of distribution names to created distributions.
    kms_key : aws_cdk.aws_kms.Key
        The shared KMS key used for encrypting S3 buckets and
        CloudWatch log groups.
    """

    bucket_map: dict[str, s3.Bucket]
    distribution_map: dict[str, cloudfront.Distribution]
    repo_map: dict[str, codecommit.IRepository]
    kms_key: kms.Key

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        shared_cfg: dict,
        **kwargs,
    ) -> None:
        if not isinstance(shared_cfg, dict):
            raise TypeError(
                f"shared_cfg must be a dict, got {type(shared_cfg).__name__}"
            )

        super().__init__(scope, construct_id, **kwargs)

        self.bucket_map = {}
        self.distribution_map = {}
        self.repo_map = {}

        # 0. KMS Key
        kms_alias = shared_cfg.get(
            "kms_key_alias", f"{construct_id}-kms-key"
        )
        self.kms_key = kms.Key(
            self,
            "SharedKmsKey",
            alias=kms_alias,
            enable_key_rotation=True,
        )
        # Allow CloudWatch Logs service to use the key
        self.kms_key.add_to_resource_policy(
            iam.PolicyStatement(
                actions=[
                    "kms:Encrypt",
                    "kms:Decrypt",
                    "kms:ReEncrypt*",
                    "kms:GenerateDataKey*",
                    "kms:DescribeKey",
                ],
                principals=[
                    iam.ServicePrincipal(
                        f"logs.{Aws.REGION}.amazonaws.com"
                    ),
                ],
                resources=["*"],
                conditions={
                    "ArnLike": {
                        "kms:EncryptionContext:aws:logs:arn": (
                            f"arn:aws:logs:{Aws.REGION}:{Aws.ACCOUNT_ID}:*"
                        ),
                    },
                },
            )
        )

        # 1. S3 Buckets
        for bucket_cfg in shared_cfg.get("bucket_configurations", []):
            raw_name: str = bucket_cfg["bucket_name"]
            construct = S3BucketConstruct(
                self,
                strip_placeholders(raw_name),
                bucket_cfg=bucket_cfg,
                bucket_map=self.bucket_map,
                encryption_key=self.kms_key,
            )
            self.bucket_map[raw_name] = construct.bucket

        # 2. CloudFront Distributions
        for cf_cfg in shared_cfg.get("cloudfront_configurations", []):
            construct = CloudFrontConstruct(
                self,
                cf_cfg["distribution_name"],
                cf_cfg=cf_cfg,
                bucket_map=self.bucket_map,
            )
            self.distribution_map[cf_cfg["distribution_name"]] = (
                construct.distribution
            )

        # 3. CodeCommit Repositories (shared/infrastructure)
        for repo_cfg in shared_cfg.get("codecommit_configurations", []):
            repo_name: str = repo_cfg["repository_name"]
            if repo_cfg.get("create_new", True):
                repo = codecommit.Repository(
                    self,
                    repo_name,
                    repository_name=repo_name,
                    description=repo_cfg.get("description", ""),
                )
            else:
                repo = codecommit.Repository.from_repository_name(
                    self, repo_name, repository_name=repo_name,
                )
            self.repo_map[repo_name] = repo

        # 4. cdk-nag suppressions
        # AwsSolutions-CFR4: The default CloudFront viewer certificate always
        # resolves to TLSv1 minimum regardless of MinimumProtocolVersion.
        # A custom domain with ACM certificate is required to enforce TLSv1.2+.
        # This is a sample/reference architecture without a custom domain.
        for dist_construct in self.node.find_all():
            if isinstance(dist_construct, cloudfront.Distribution):
                cdk_nag.NagSuppressions.add_resource_suppressions(
                    dist_construct,
                    suppressions=[
                        cdk_nag.NagPackSuppression(
                            id="AwsSolutions-CFR4",
                            reason=(
                                "This sample uses the default CloudFront viewer certificate "
                                "(*.cloudfront.net). The default certificate's minimum TLS "
                                "version is controlled by AWS and cannot be overridden. "
                                "For production use, configure a custom domain with an ACM "
                                "certificate and set SslSupportMethod to 'sni-only' to "
                                "enforce TLSv1.2+. See: "
                                "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/secure-connections-supported-viewer-protocols-ciphers.html"
                            ),
                        ),
                    ],
                )
