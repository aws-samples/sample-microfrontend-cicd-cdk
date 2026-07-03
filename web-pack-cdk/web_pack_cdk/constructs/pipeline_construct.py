"""CodePipeline + EventBridge construct.

Provides :class:`PipelineConstruct`, a single-responsibility CDK construct
that creates one AWS CodePipeline with its stages and automatically
provisions an EventBridge rule that triggers the pipeline whenever the
configured branch is updated in the CodeCommit repository.
"""

from __future__ import annotations

from aws_cdk import (
    aws_codebuild as codebuild,
    aws_codecommit as codecommit,
    aws_codepipeline as codepipeline,
    aws_codepipeline_actions as codepipeline_actions,
    aws_events as events,
    aws_events_targets as targets,
    aws_iam as iam,
    aws_kms as kms,
    aws_s3 as s3,
)
from constructs import Construct

from web_pack_cdk.constants import CODEPIPELINE_EVENTBRIDGE_TRIGGER


class PipelineConstruct(Construct):
    """Create a CodePipeline with stages and an auto EventBridge trigger.

    After construction the pipeline is available as :attr:`pipeline`.

    Parameters
    ----------
    scope:
        The parent CDK construct.
    construct_id:
        Logical ID for this construct within *scope*.
    pl_cfg:
        Dictionary describing the pipeline.  **Required keys:**

        * ``pipeline_name`` (``str``)
        * ``stages`` (``list[dict]``) — each stage must have
          ``stage_name`` and ``actions``.

        Optional keys: ``restart_execution_on_update``.
    pipeline_role:
        IAM role the pipeline assumes.
    repo_map:
        Lookup map of repository names → :class:`codecommit.IRepository`.
    build_project_map:
        Lookup map of project names → :class:`codebuild.Project`.
    bucket_map:
        Lookup map of bucket names → :class:`s3.Bucket`.
    branch:
        Git branch name the source action and EventBridge rule target.
    env_name:
        Environment identifier (e.g. ``"dev"``) used in resource naming.

    Raises
    ------
    TypeError
        If any of the dict/role arguments have the wrong type.
    ValueError
        If *pl_cfg* is missing ``pipeline_name`` or ``stages``, or if
        *branch* / *env_name* are empty strings.

    Attributes
    ----------
    pipeline : aws_cdk.aws_codepipeline.Pipeline
        The created CodePipeline.
    """

    pipeline: codepipeline.Pipeline

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        pl_cfg: dict,
        pipeline_role: iam.Role,
        repo_map: dict[str, codecommit.IRepository],
        build_project_map: dict[str, codebuild.Project],
        bucket_map: dict[str, s3.Bucket],
        branch: str,
        env_name: str,
        logging_bucket: s3.IBucket | None = None,
        encryption_key: kms.IKey | None = None,
    ) -> None:
        # --- input validation ---
        if not isinstance(pl_cfg, dict):
            raise TypeError(
                f"pl_cfg must be a dict, got {type(pl_cfg).__name__}"
            )
        if not isinstance(pipeline_role, iam.Role):
            raise TypeError(
                f"pipeline_role must be an iam.Role, got {type(pipeline_role).__name__}"
            )
        for arg_name, arg_val in [
            ("repo_map", repo_map),
            ("build_project_map", build_project_map),
            ("bucket_map", bucket_map),
        ]:
            if not isinstance(arg_val, dict):
                raise TypeError(
                    f"{arg_name} must be a dict, got {type(arg_val).__name__}"
                )
        if "pipeline_name" not in pl_cfg:
            raise ValueError("pl_cfg must contain a 'pipeline_name' key")
        if "stages" not in pl_cfg or not pl_cfg["stages"]:
            raise ValueError("pl_cfg must contain a non-empty 'stages' list")
        if not branch:
            raise ValueError("branch must be a non-empty string")
        if not env_name:
            raise ValueError("env_name must be a non-empty string")

        super().__init__(scope, construct_id)

        # Create a dedicated artifact bucket with server access logging
        # to satisfy AwsSolutions-S1.
        artifact_bucket = s3.Bucket(
            self,
            "ArtifactsBucket",
            encryption=s3.BucketEncryption.KMS if encryption_key else s3.BucketEncryption.S3_MANAGED,
            encryption_key=encryption_key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            server_access_logs_bucket=logging_bucket,
            server_access_logs_prefix=f"s3-access-logs/pipeline-artifacts/{pl_cfg['pipeline_name']}/" if logging_bucket else None,
        )

        self.pipeline = codepipeline.Pipeline(
            self,
            "Pipeline",
            pipeline_name=pl_cfg["pipeline_name"],
            role=pipeline_role,
            restart_execution_on_update=pl_cfg.get(
                "restart_execution_on_update", True
            ),
            artifact_bucket=artifact_bucket,
        )

        for stage_cfg in pl_cfg.get("stages", []):
            actions: list = [
                a
                for action_cfg in stage_cfg.get("actions", [])
                if (
                    a := self._build_action(
                        action_cfg,
                        repo_map,
                        build_project_map,
                        bucket_map,
                        branch,
                        s3_deploy_enabled=pl_cfg.get("s3_deploy_enabled", True),
                    )
                )
            ]
            if actions:
                self.pipeline.add_stage(
                    stage_name=stage_cfg["stage_name"], actions=actions
                )

        # Auto-create EventBridge rule
        self._create_eventbridge(pl_cfg, repo_map, branch, env_name)

    # ---------------------------------------------------------------
    # Action factory
    # ---------------------------------------------------------------

    @staticmethod
    def _build_action(
        cfg: dict,
        repo_map: dict[str, codecommit.IRepository],
        build_project_map: dict[str, codebuild.Project],
        bucket_map: dict[str, s3.Bucket],
        branch: str,
        s3_deploy_enabled: bool = True,
    ) -> codepipeline_actions.Action | None:
        """Create a single pipeline action from a config dictionary.

        Parameters
        ----------
        cfg:
            Action configuration with at least ``provider`` and
            ``action_name`` keys.
        repo_map:
            CodeCommit repository lookup.
        build_project_map:
            CodeBuild project lookup.
        bucket_map:
            S3 bucket lookup.
        branch:
            Branch name for the CodeCommit source action.
        s3_deploy_enabled:
            When ``False``, S3 deploy actions are skipped.

        Returns
        -------
        codepipeline_actions.Action | None
            The created action, or ``None`` for unrecognised providers
            or skipped S3 actions.
        """
        provider: str = cfg["provider"]
        run_order: int = cfg.get("run_order", 1)

        if provider == "CodeCommit":
            repo = repo_map[cfg["codecommit_repo_ref"]]
            # trigger=NONE because the pipeline is triggered via the single
            # EventBridge rule created explicitly in _create_eventbridge().
            # Using CodeCommitTrigger.EVENTS here would make CDK create a
            # second, redundant EventBridge rule for the same purpose.
            return codepipeline_actions.CodeCommitSourceAction(
                action_name=cfg["action_name"],
                repository=repo,
                branch=branch,
                output=codepipeline.Artifact(
                    cfg.get("output_artifact", "SourceOutput")
                ),
                trigger=codepipeline_actions.CodeCommitTrigger.NONE,
                run_order=run_order,
            )

        if provider == "CodeBuild":
            project = build_project_map[cfg["codebuild_project_ref"]]
            inp = codepipeline.Artifact(
                cfg.get("input_artifact", "SourceOutput")
            )
            out = (
                codepipeline.Artifact(cfg["output_artifact"])
                if cfg.get("output_artifact")
                else None
            )
            return codepipeline_actions.CodeBuildAction(
                action_name=cfg["action_name"],
                project=project,
                input=inp,
                outputs=[out] if out else None,
                run_order=run_order,
            )

        if provider == "Manual":
            return codepipeline_actions.ManualApprovalAction(
                action_name=cfg["action_name"],
                additional_information=cfg.get("custom_data", ""),
                run_order=run_order,
            )

        if provider == "S3":
            if not s3_deploy_enabled:
                return None
            return codepipeline_actions.S3DeployAction(
                action_name=cfg["action_name"],
                bucket=bucket_map[cfg["s3_bucket_ref"]],
                input=codepipeline.Artifact(
                    cfg.get("input_artifact", "BuildOutput")
                ),
                extract=cfg.get("extract", True),
                object_key=cfg.get("s3_object_key", "") or None,
                run_order=run_order,
            )

        return None

    # ---------------------------------------------------------------
    # EventBridge auto-creation
    # ---------------------------------------------------------------

    def _create_eventbridge(
        self,
        pl_cfg: dict,
        repo_map: dict[str, codecommit.IRepository],
        branch: str,
        env_name: str,
    ) -> None:
        """Create an EventBridge rule that triggers this pipeline.

        Scans the pipeline's Source stage for a CodeCommit action and
        creates a rule that fires on ``referenceCreated`` /
        ``referenceUpdated`` events for the configured *branch*.

        Parameters
        ----------
        pl_cfg:
            Pipeline configuration dictionary.
        repo_map:
            CodeCommit repository lookup.
        branch:
            Branch name to listen for.
        env_name:
            Environment identifier for resource naming.
        """
        source_repo: codecommit.IRepository | None = None
        for stage in pl_cfg.get("stages", []):
            for action in stage.get("actions", []):
                if action.get("provider") == "CodeCommit":
                    source_repo = repo_map.get(
                        action["codecommit_repo_ref"]
                    )
                    break
            if source_repo:
                break

        if not source_repo:
            return

        eb_role: iam.Role = iam.Role(
            self,
            "eventbridge-role",
            role_name=f"sfc-eb-trigger-{pl_cfg['pipeline_name']}",
            assumed_by=iam.ServicePrincipal("events.amazonaws.com"),
        )
        eb_role.add_to_policy(
            iam.PolicyStatement(
                actions=CODEPIPELINE_EVENTBRIDGE_TRIGGER,
                resources=[self.pipeline.pipeline_arn],
            )
        )

        rule: events.Rule = events.Rule(
            self,
            "eventbridge-rule",
            rule_name=f"{pl_cfg['pipeline_name']}-trigger",
            description=(
                f"Triggers {pl_cfg['pipeline_name']} on "
                f"{branch} branch changes"
            ),
            event_pattern=events.EventPattern(
                source=["aws.codecommit"],
                detail_type=["CodeCommit Repository State Change"],
                resources=[source_repo.repository_arn],
                detail={
                    "event": ["referenceCreated", "referenceUpdated"],
                    "referenceType": ["branch"],
                    "referenceName": [branch],
                },
            ),
        )
        rule.add_target(
            targets.CodePipeline(self.pipeline, event_role=eb_role)
        )
