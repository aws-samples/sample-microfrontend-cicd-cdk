"""Per-frontend-microservice stack.

Provides :class:`FrontendMicroserviceStack`, which creates the full CI/CD
pipeline for a single frontend microservice:

1. **CodeCommit** repository (create new or import existing)
2. **IAM roles** for CodeBuild, CodePipeline, and EventBridge
3. **CodeBuild** projects (build, test, deploy)
4. **CodePipeline** with stages: Source → Build+Test (parallel) →
   Approval → S3 Deploy → PostDeploy
5. **EventBridge** rule that triggers the pipeline on branch pushes

Each microservice gets its own stack so it can be deployed, updated, or
torn down independently.  It receives the shared ``bucket_map`` from
:class:`~web_pack_cdk.stacks.shared_stack.SharedInfraStack` for
cross-stack S3 references.
"""

from __future__ import annotations

from aws_cdk import (
    Stack,
    aws_codecommit as codecommit,
    aws_iam as iam,
    aws_kms as kms,
    aws_s3 as s3,
)
import cdk_nag
from constructs import Construct

from web_pack_cdk.constants import (
    CLOUDFRONT_INVALIDATION,
    CLOUDWATCH_LOGS_WRITE,
    CODEBUILD_PIPELINE_TRIGGER,
    CODECOMMIT_PIPELINE_SOURCE,
    KMS_ENCRYPT_DECRYPT,
    S3_READ_WRITE,
    SSM_GET_PARAMETER,
)
from web_pack_cdk.constructs.codebuild_construct import CodeBuildConstruct
from web_pack_cdk.constructs.pipeline_construct import PipelineConstruct


class FrontendMicroserviceStack(Stack):
    """Create CI/CD resources for a single frontend microservice.

    Parameters
    ----------
    scope:
        The parent CDK app or stage.
    construct_id:
        Logical stack ID (e.g. ``"dev-frontend-microservice-content-aggregator"``).
    ms_cfg:
        One element from the ``microservices`` array in the environment
        config JSON.  **Required keys:**

        * ``name`` (``str``) — microservice identifier used in resource
          naming.
        * ``artifact_bucket_ref`` (``str``) — raw bucket name from
          ``bucket_map`` for the pipeline artifact / logging bucket.
          Build and test CodeBuild roles get read/write on this bucket.
        * ``deploy_bucket_ref`` (``str``) — raw bucket name for the
          web content bucket.  The deploy CodeBuild role gets
          read/write on this bucket plus CloudFront invalidation.
        * ``codecommit_configurations`` (``list[dict]``) — each entry
          must have ``repository_name`` (``str``).  Set ``create_new``
          to ``false`` to import an existing repository instead of
          creating a new one (defaults to ``true``).
        * ``codebuild_configurations`` (``list[dict]``) — each entry
          must include ``role_type`` (``"build_test"`` or ``"deploy"``)
          to assign the correct least-privilege IAM role.
        * ``codepipeline_configurations`` (``list[dict]``)
    env_name:
        Environment identifier (e.g. ``"dev"``).  Prepended to all
        resource names.
    branch:
        Git branch name the source action and EventBridge rule target.
    bucket_map:
        Shared bucket lookup from :class:`SharedInfraStack`.
    **kwargs:
        Forwarded to :class:`aws_cdk.Stack` (e.g. ``env``).

    Raises
    ------
    TypeError
        If *ms_cfg* or *bucket_map* is not a ``dict``.
    ValueError
        If *ms_cfg* is missing the ``name`` key, or *env_name* /
        *branch* are empty strings.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        ms_cfg: dict,
        env_name: str,
        branch: str,
        bucket_map: dict[str, s3.Bucket],
        kms_key: kms.IKey | None = None,
        distribution_arns: list[str] | None = None,
        distribution_map: dict[str, object] | None = None,
        **kwargs,
    ) -> None:
        # --- input validation ---
        if not isinstance(ms_cfg, dict):
            raise TypeError(
                f"ms_cfg must be a dict, got {type(ms_cfg).__name__}"
            )
        if not isinstance(bucket_map, dict):
            raise TypeError(
                f"bucket_map must be a dict, got {type(bucket_map).__name__}"
            )
        if "name" not in ms_cfg:
            raise ValueError("ms_cfg must contain a 'name' key")
        if not env_name:
            raise ValueError("env_name must be a non-empty string")
        if not branch:
            raise ValueError("branch must be a non-empty string")

        super().__init__(scope, construct_id, **kwargs)

        ms_name: str = ms_cfg["name"]

        # Resolve bucket references for least-privilege scoping
        artifact_bucket_ref: str | None = ms_cfg.get("artifact_bucket_ref")
        deploy_bucket_ref: str | None = ms_cfg.get("deploy_bucket_ref")
        artifact_bucket: s3.IBucket | None = (
            bucket_map.get(artifact_bucket_ref) if artifact_bucket_ref else None
        )
        deploy_bucket: s3.IBucket | None = (
            bucket_map.get(deploy_bucket_ref) if deploy_bucket_ref else None
        )

        # 1. CodeCommit repositories — create new or import existing
        repo_map: dict[str, codecommit.IRepository] = {}
        for repo_cfg in ms_cfg.get("codecommit_configurations", []):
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
            repo_map[repo_name] = repo

        first_repo: codecommit.IRepository | None = next(
            iter(repo_map.values()), None
        )

        # 2. IAM — CodeBuild role for build/test (artifact bucket only)
        build_test_role: iam.Role = iam.Role(
            self,
            f"{env_name}-codebuild-build-test-role-{ms_name}",
            role_name=f"{env_name}-sfc-{ms_name}-codebuild-build-test-role",
            assumed_by=iam.ServicePrincipal("codebuild.amazonaws.com"),
        )
        if artifact_bucket:
            artifact_bucket.grant_read_write(build_test_role)

        # 3. IAM — CodeBuild role for deploy (deploy bucket + CloudFront)
        deploy_role: iam.Role = iam.Role(
            self,
            f"{env_name}-codebuild-deploy-role-{ms_name}",
            role_name=f"{env_name}-sfc-{ms_name}-codebuild-deploy-role",
            assumed_by=iam.ServicePrincipal("codebuild.amazonaws.com"),
        )
        if deploy_bucket:
            deploy_bucket.grant_read_write(deploy_role)

        # Role lookup by role_type
        role_map: dict[str, iam.Role] = {
            "build_test": build_test_role,
            "deploy": deploy_role,
        }

        # 4. CodeBuild projects
        build_project_map: dict[str, object] = {}
        codebuild_constructs: list[CodeBuildConstruct] = []
        log_retention_days: int = ms_cfg.get("log_retention_days", 90)

        # Resolve CloudFront distribution ID for deploy projects
        cf_distribution_refs: list[str] = ms_cfg.get("cloudfront_distribution_refs", [])
        resolved_distribution_id: str | None = None
        if cf_distribution_refs and distribution_map:
            first_cf_ref = cf_distribution_refs[0]
            dist = distribution_map.get(first_cf_ref)
            if dist is not None:
                resolved_distribution_id = dist.distribution_id

        for cb_cfg in ms_cfg.get("codebuild_configurations", []):
            # Inject DISTRIBUTION_ID into deploy projects if resolved
            if resolved_distribution_id and cb_cfg.get("role_type") == "deploy":
                env_section = cb_cfg.get("environment", {})
                env_vars_list = env_section.get("environment_variables", [])
                for ev in env_vars_list:
                    if ev["name"] == "DISTRIBUTION_ID" and not ev.get("value"):
                        ev["value"] = resolved_distribution_id

            role_type: str = cb_cfg.get("role_type", "build_test")
            codebuild_role = role_map.get(role_type, build_test_role)
            construct = CodeBuildConstruct(
                self,
                cb_cfg["project_name"],
                cb_cfg=cb_cfg,
                role=codebuild_role,
                repo=first_repo,
                encryption_key=kms_key,
                log_retention_days=log_retention_days,
            )
            build_project_map[cb_cfg["project_name"]] = construct.project
            codebuild_constructs.append(construct)

        # Collect log group ARNs for scoped CloudWatch Logs permissions
        log_group_arns: list[str] = []
        for cb_construct in codebuild_constructs:
            if cb_construct.log_group is not None:
                log_group_arns.append(cb_construct.log_group.log_group_arn)
                log_group_arns.append(f"{cb_construct.log_group.log_group_arn}:*")

        # 4b. Scoped CloudWatch Logs policies (after log groups are known)
        cw_resources = log_group_arns if log_group_arns else ["*"]
        build_test_role.add_to_policy(
            iam.PolicyStatement(
                actions=CLOUDWATCH_LOGS_WRITE,
                resources=cw_resources,
            )
        )
        deploy_role.add_to_policy(
            iam.PolicyStatement(
                actions=CLOUDWATCH_LOGS_WRITE,
                resources=cw_resources,
            )
        )

        # 4c. CloudFront invalidation — scoped to distribution ARNs
        cf_resources = distribution_arns if distribution_arns else ["*"]
        deploy_role.add_to_policy(
            iam.PolicyStatement(
                actions=CLOUDFRONT_INVALIDATION,
                resources=cf_resources,
            )
        )

        # 4d. KMS permissions — if a shared KMS key is provided
        if kms_key is not None:
            kms_statement = iam.PolicyStatement(
                actions=KMS_ENCRYPT_DECRYPT,
                resources=[kms_key.key_arn],
            )
            build_test_role.add_to_policy(kms_statement)
            deploy_role.add_to_policy(
                iam.PolicyStatement(
                    actions=KMS_ENCRYPT_DECRYPT,
                    resources=[kms_key.key_arn],
                )
            )

        # 4e. SSM Parameter Store — only grant when PARAMETER_STORE
        #     type env vars are configured in codebuild projects.
        uses_ssm = any(
            ev.get("type") == "PARAMETER_STORE"
            for cb_cfg in ms_cfg.get("codebuild_configurations", [])
            for ev in cb_cfg.get("environment", {}).get(
                "environment_variables", []
            )
        )
        if uses_ssm:
            ssm_statement = iam.PolicyStatement(
                actions=SSM_GET_PARAMETER,
                resources=["*"],
            )
            build_test_role.add_to_policy(ssm_statement)
            deploy_role.add_to_policy(
                iam.PolicyStatement(
                    actions=SSM_GET_PARAMETER,
                    resources=["*"],
                )
            )

        # 4f. CDK bootstrap roles — allow deploy CodeBuild roles to assume them
        #     during cdk synth/deploy for lookups, asset publishing, and deployment.
        cdk_bootstrap_roles_statement = iam.PolicyStatement(
            actions=["sts:AssumeRole"],
            resources=[
                f"arn:aws:iam::{self.account}:role/cdk-hnb659fds-lookup-role-{self.account}-{self.region}",
                f"arn:aws:iam::{self.account}:role/cdk-hnb659fds-file-publishing-role-{self.account}-{self.region}",
                f"arn:aws:iam::{self.account}:role/cdk-hnb659fds-deploy-role-{self.account}-{self.region}",
                f"arn:aws:iam::{self.account}:role/cdk-hnb659fds-image-publishing-role-{self.account}-{self.region}",
            ],
        )
        build_test_role.add_to_policy(cdk_bootstrap_roles_statement)
        deploy_role.add_to_policy(cdk_bootstrap_roles_statement)

        # 5. IAM — CodePipeline role (scoped to specific resources)
        pipeline_role: iam.Role = iam.Role(
            self,
            f"{env_name}-pipeline-role-{ms_name}",
            role_name=f"{env_name}-sfc-{ms_name}-pipeline-role",
            assumed_by=iam.ServicePrincipal("codepipeline.amazonaws.com"),
        )
        # CodeCommit — scoped to the repos in this microservice
        repo_arns: list[str] = [r.repository_arn for r in repo_map.values()]
        if repo_arns:
            pipeline_role.add_to_policy(
                iam.PolicyStatement(
                    actions=CODECOMMIT_PIPELINE_SOURCE,
                    resources=repo_arns,
                )
            )
        # CodeBuild — scoped to the build projects in this microservice
        project_arns: list[str] = [
            p.project_arn for p in build_project_map.values()
        ]
        if project_arns:
            pipeline_role.add_to_policy(
                iam.PolicyStatement(
                    actions=CODEBUILD_PIPELINE_TRIGGER,
                    resources=project_arns,
                )
            )
        # S3 — scoped to artifact and deploy buckets
        scoped_bucket_arns: list[str] = []
        for b in [artifact_bucket, deploy_bucket]:
            if b:
                scoped_bucket_arns.extend([b.bucket_arn, f"{b.bucket_arn}/*"])
        if scoped_bucket_arns:
            pipeline_role.add_to_policy(
                iam.PolicyStatement(
                    actions=S3_READ_WRITE,
                    resources=scoped_bucket_arns,
                )
            )

        # 6. CodePipeline + auto EventBridge
        # Resolve the logging bucket for pipeline artifact logging (AwsSolutions-S1)
        logging_bucket_ref: str | None = None
        for bname in bucket_map:
            if "logging" in bname:
                logging_bucket_ref = bname
                break
        pipeline_logging_bucket: s3.IBucket | None = (
            bucket_map.get(logging_bucket_ref) if logging_bucket_ref else None
        )

        for pl_cfg in ms_cfg.get("codepipeline_configurations", []):
            PipelineConstruct(
                self,
                pl_cfg["pipeline_name"],
                pl_cfg=pl_cfg,
                pipeline_role=pipeline_role,
                repo_map=repo_map,
                build_project_map=build_project_map,
                bucket_map=bucket_map,
                branch=branch,
                env_name=env_name,
                logging_bucket=pipeline_logging_bucket,
                encryption_key=kms_key,
            )

        # 7. cdk-nag suppressions for AwsSolutions-IAM5
        # CDK's grant_read_write() and CodeBuild/CodePipeline auto-generated
        # policies use wildcard suffixes (s3:GetObject*, s3:List*, etc.) that
        # are scoped to specific bucket ARNs. These are the standard CDK patterns
        # and represent acceptable least-privilege for CI/CD operations.
        # See: https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_s3.Bucket.html#grantwbrreadwbrwriteidentity-objectskeypattern
        iam5_wildcard_actions = [
            "Action::s3:Abort*",
            "Action::s3:DeleteObject*",
            "Action::s3:GetBucket*",
            "Action::s3:GetObject*",
            "Action::s3:List*",
            "Action::s3:PutObject*",
            "Action::kms:GenerateDataKey*",
            "Action::kms:ReEncrypt*",
        ]

        # Suppress IAM5 on CodeBuild roles (wildcards from grant_read_write and
        # auto-generated CodeBuild report/log policies)
        for role in [build_test_role, deploy_role, pipeline_role]:
            cdk_nag.NagSuppressions.add_resource_suppressions(
                role,
                suppressions=[
                    cdk_nag.NagPackSuppression(
                        id="AwsSolutions-IAM5",
                        reason=(
                            "Wildcard actions (s3:GetObject*, s3:List*, kms:GenerateDataKey*, etc.) "
                            "are generated by CDK's Bucket.grant_read_write() and are scoped to "
                            "specific bucket ARNs. CodeBuild report-group and log-group wildcards "
                            "are required by the service and scoped to this project's resources. "
                            "See https://docs.aws.amazon.com/codebuild/latest/userguide/auth-and-access-control-iam-identity-based-access-control.html"
                        ),
                        applies_to=[
                            *iam5_wildcard_actions,
                            # Resource-level wildcards: bucket/*  and log-group:*
                            {"regex": "/Resource::.*\\*/g"},
                        ],
                    ),
                ],
                apply_to_children=True,
            )

        # Suppress IAM5 on pipeline construct (action roles created by CDK)
        for pl_cfg in ms_cfg.get("codepipeline_configurations", []):
            pipeline_node = self.node.find_child(pl_cfg["pipeline_name"])
            if pipeline_node:
                cdk_nag.NagSuppressions.add_resource_suppressions_by_path(
                    self,
                    path_nag_prefix := f"{self.stack_name}/{pl_cfg['pipeline_name']}",
                    suppressions=[
                        cdk_nag.NagPackSuppression(
                            id="AwsSolutions-IAM5",
                            reason=(
                                "Pipeline action roles (Source, Deploy) use wildcard actions "
                                "generated by CDK's CodePipeline construct. These are scoped "
                                "to the pipeline's artifact bucket and deploy bucket ARNs. "
                                "This is the standard CDK pattern for CodePipeline."
                            ),
                            applies_to=[
                                *iam5_wildcard_actions,
                                {"regex": "/Resource::.*\\*/g"},
                            ],
                        ),
                    ],
                    apply_to_children=True,
                )
