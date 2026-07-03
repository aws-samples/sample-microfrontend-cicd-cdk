"""CodeBuild project construct.

Provides :class:`CodeBuildConstruct`, a single-responsibility CDK construct
that creates one AWS CodeBuild project from a configuration dictionary.
It handles build image selection, compute type, environment variables,
buildspec resolution from source, and CloudWatch logging.
"""

from __future__ import annotations

from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_codebuild as codebuild,
    aws_codecommit as codecommit,
    aws_iam as iam,
    aws_kms as kms,
    aws_logs as logs,
)
from constructs import Construct


class CodeBuildConstruct(Construct):
    """Create a single CodeBuild project from a config dictionary.

    After construction the project is available as :attr:`project`.

    Parameters
    ----------
    scope:
        The parent CDK construct.
    construct_id:
        Logical ID for this construct within *scope*.
    cb_cfg:
        Dictionary describing the CodeBuild project.  **Required keys:**

        * ``project_name`` (``str``)
        * ``build_spec`` (``str``) — filename in the source repo
          (e.g. ``"build-buildspec.yaml"``).

        Optional keys: ``description``, ``environment`` (with sub-keys
        ``build_image``, ``compute_type``, ``privileged_mode``,
        ``environment_variables``), ``timeout_in_minutes``, ``logging``.
    role:
        IAM role the CodeBuild project assumes during builds.
    repo:
        Optional CodeCommit repository (created or imported) to set as
        the project source.  When the project is triggered via
        CodePipeline the pipeline overrides the source with its own
        artifact, but setting a source here satisfies CDK's validation
        for ``BuildSpec.from_source_filename``.

    Raises
    ------
    TypeError
        If *cb_cfg* is not a ``dict`` or *role* is not an
        :class:`~aws_cdk.aws_iam.Role`.
    ValueError
        If *cb_cfg* is missing ``project_name`` or ``build_spec``.

    Attributes
    ----------
    project : aws_cdk.aws_codebuild.Project
        The created CodeBuild project.
    log_group : aws_cdk.aws_logs.LogGroup | None
        The CloudWatch log group created for this project, or ``None``
        if CloudWatch logging is not enabled.
    """

    project: codebuild.Project
    log_group: logs.LogGroup | None

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cb_cfg: dict,
        role: iam.Role,
        repo: codecommit.IRepository | None = None,
        encryption_key: kms.IKey | None = None,
        log_retention_days: int = 90,
    ) -> None:
        if not isinstance(cb_cfg, dict):
            raise TypeError(
                f"cb_cfg must be a dict, got {type(cb_cfg).__name__}"
            )
        if not isinstance(role, iam.Role):
            raise TypeError(
                f"role must be an iam.Role, got {type(role).__name__}"
            )
        if "project_name" not in cb_cfg:
            raise ValueError("cb_cfg must contain a 'project_name' key")
        if "build_spec" not in cb_cfg:
            raise ValueError("cb_cfg must contain a 'build_spec' key")

        super().__init__(scope, construct_id)

        self.log_group = None

        env_cfg: dict = cb_cfg.get("environment", {})
        build_image: codebuild.IBuildImage = self._build_image(
            env_cfg.get("build_image", "")
        )
        compute_type: codebuild.ComputeType = self._compute_type(
            env_cfg.get("compute_type", "BUILD_GENERAL1_SMALL")
        )
        env_vars: dict[str, codebuild.BuildEnvironmentVariable] = (
            self._env_vars(env_cfg.get("environment_variables", []))
        )
        logging_opts: codebuild.LoggingOptions | None = self._logging(
            cb_cfg, encryption_key, log_retention_days
        )

        source_cfg: codebuild.ISource | None = None
        if repo is not None:
            source_cfg = codebuild.Source.code_commit(repository=repo)

        self.project = codebuild.Project(
            self,
            "Project",
            project_name=cb_cfg["project_name"],
            description=cb_cfg.get("description", ""),
            role=role,
            source=source_cfg,
            build_spec=codebuild.BuildSpec.from_source_filename(
                cb_cfg["build_spec"]
            ),
            environment=codebuild.BuildEnvironment(
                build_image=build_image,
                compute_type=compute_type,
                privileged=env_cfg.get("privileged_mode", False),
                environment_variables=env_vars,
            ),
            timeout=Duration.minutes(cb_cfg.get("timeout_in_minutes", 30)),
            logging=logging_opts,
            encryption_key=encryption_key,
        )

    # ---------------------------------------------------------------
    # Static mapping helpers
    # ---------------------------------------------------------------

    @staticmethod
    def _build_image(name: str) -> codebuild.IBuildImage:
        """Map a Docker image identifier to a CDK build image constant.

        Parameters
        ----------
        name:
            Full image path, e.g.
            ``"aws/codebuild/amazonlinux2-x86_64-standard:5.0"``.

        Returns
        -------
        codebuild.IBuildImage
            Matching constant, defaulting to ``AMAZON_LINUX_2_5``.
        """
        return {
            "aws/codebuild/amazonlinux2-x86_64-standard:5.0": codebuild.LinuxBuildImage.AMAZON_LINUX_2_5,
            "aws/codebuild/amazonlinux2-x86_64-standard:4.0": codebuild.LinuxBuildImage.AMAZON_LINUX_2_4,
            "aws/codebuild/amazonlinux2-x86_64-standard:3.0": codebuild.LinuxBuildImage.AMAZON_LINUX_2_3,
        }.get(name, codebuild.LinuxBuildImage.AMAZON_LINUX_2_5)

    @staticmethod
    def _compute_type(name: str) -> codebuild.ComputeType:
        """Map a compute type string to a CDK enum.

        Parameters
        ----------
        name:
            One of ``BUILD_GENERAL1_SMALL``, ``BUILD_GENERAL1_MEDIUM``,
            ``BUILD_GENERAL1_LARGE``.

        Returns
        -------
        codebuild.ComputeType
            Matching enum, defaulting to ``SMALL``.
        """
        return {
            "BUILD_GENERAL1_SMALL": codebuild.ComputeType.SMALL,
            "BUILD_GENERAL1_MEDIUM": codebuild.ComputeType.MEDIUM,
            "BUILD_GENERAL1_LARGE": codebuild.ComputeType.LARGE,
        }.get(name, codebuild.ComputeType.SMALL)

    @staticmethod
    def _env_vars(
        env_list: list[dict],
    ) -> dict[str, codebuild.BuildEnvironmentVariable]:
        """Convert a list of env-var dicts to CDK environment variables.

        Parameters
        ----------
        env_list:
            Each element must have ``name`` and ``value`` keys.
            Optional ``type`` key (``PLAINTEXT``, ``PARAMETER_STORE``,
            ``SECRETS_MANAGER``).

        Returns
        -------
        dict[str, codebuild.BuildEnvironmentVariable]
            Mapping of variable name → CDK variable object.
        """
        result: dict[str, codebuild.BuildEnvironmentVariable] = {}
        type_map = {
            "PARAMETER_STORE": codebuild.BuildEnvironmentVariableType.PARAMETER_STORE,
            "SECRETS_MANAGER": codebuild.BuildEnvironmentVariableType.SECRETS_MANAGER,
        }
        for ev in env_list:
            ev_type = type_map.get(
                ev.get("type", ""),
                codebuild.BuildEnvironmentVariableType.PLAINTEXT,
            )
            result[ev["name"]] = codebuild.BuildEnvironmentVariable(
                value=ev["value"], type=ev_type
            )
        return result

    @staticmethod
    def _retention_days(days: int) -> logs.RetentionDays:
        """Map an integer number of days to a :class:`logs.RetentionDays` enum.

        Parameters
        ----------
        days:
            Retention period in days.

        Returns
        -------
        logs.RetentionDays
            The matching enum value, defaulting to ``THREE_MONTHS``.
        """
        mapping: dict[int, logs.RetentionDays] = {
            1: logs.RetentionDays.ONE_DAY,
            3: logs.RetentionDays.THREE_DAYS,
            5: logs.RetentionDays.FIVE_DAYS,
            7: logs.RetentionDays.ONE_WEEK,
            14: logs.RetentionDays.TWO_WEEKS,
            30: logs.RetentionDays.ONE_MONTH,
            60: logs.RetentionDays.TWO_MONTHS,
            90: logs.RetentionDays.THREE_MONTHS,
            120: logs.RetentionDays.FOUR_MONTHS,
            150: logs.RetentionDays.FIVE_MONTHS,
            180: logs.RetentionDays.SIX_MONTHS,
            365: logs.RetentionDays.ONE_YEAR,
            400: logs.RetentionDays.THIRTEEN_MONTHS,
            545: logs.RetentionDays.EIGHTEEN_MONTHS,
            731: logs.RetentionDays.TWO_YEARS,
            1096: logs.RetentionDays.THREE_YEARS,
            1827: logs.RetentionDays.FIVE_YEARS,
            2192: logs.RetentionDays.SIX_YEARS,
            2557: logs.RetentionDays.SEVEN_YEARS,
            2922: logs.RetentionDays.EIGHT_YEARS,
            3288: logs.RetentionDays.NINE_YEARS,
            3653: logs.RetentionDays.TEN_YEARS,
        }
        return mapping.get(days, logs.RetentionDays.THREE_MONTHS)

    def _logging(
        self,
        cb_cfg: dict,
        encryption_key: kms.IKey | None = None,
        log_retention_days: int = 90,
    ) -> codebuild.LoggingOptions | None:
        """Build CloudWatch logging options from the ``logging`` section of *cb_cfg*.

        Creates a dedicated CloudWatch log group with the configured
        retention period (default 90 days).

        Parameters
        ----------
        cb_cfg:
            The full CodeBuild config dict (reads ``logging.cloudwatch``
            sub-key).
        encryption_key:
            Optional KMS key for log group encryption.
        log_retention_days:
            Number of days to retain logs (default 90).

        Returns
        -------
        codebuild.LoggingOptions | None
            CloudWatch logging options, or ``None`` if logging is not
            enabled.
        """
        log_cfg: dict = cb_cfg.get("logging", {})
        cw_cfg: dict = log_cfg.get("cloudwatch", {})

        if not cw_cfg.get("enabled"):
            return None

        log_group = logs.LogGroup(
            self,
            "LogGroup",
            log_group_name=cw_cfg["group_name"],
            retention=self._retention_days(log_retention_days),
            encryption_key=encryption_key,
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.log_group = log_group

        return codebuild.LoggingOptions(
            cloud_watch=codebuild.CloudWatchLoggingOptions(
                enabled=True, log_group=log_group
            ),
        )
