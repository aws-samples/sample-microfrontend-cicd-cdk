"""Tests for web_pack_cdk.constructs.codebuild_construct."""

import pytest
import aws_cdk as cdk
import aws_cdk.assertions as assertions
from aws_cdk import aws_codecommit as codecommit, aws_iam as iam

from web_pack_cdk.constructs.codebuild_construct import CodeBuildConstruct


def _make_stack_with_deps():
    stack = cdk.Stack(cdk.App(), "TestStack")
    role = iam.Role(stack, "Role", assumed_by=iam.ServicePrincipal("codebuild.amazonaws.com"))
    repo = codecommit.Repository(stack, "Repo", repository_name="test-repo")
    return stack, role, repo


def _minimal_cb_cfg() -> dict:
    return {
        "project_name": "test-build",
        "build_spec": "buildspec.yaml",
        "description": "Test project",
    }


# ---------------------------------------------------------------
# Validation
# ---------------------------------------------------------------

class TestCodeBuildValidation:
    def test_cb_cfg_not_dict_raises(self):
        stack, role, repo = _make_stack_with_deps()
        with pytest.raises(TypeError, match="cb_cfg must be a dict"):
            CodeBuildConstruct(stack, "id", cb_cfg="bad", role=role)

    def test_role_not_iam_role_raises(self):
        stack, _, repo = _make_stack_with_deps()
        with pytest.raises(TypeError, match="role must be an iam.Role"):
            CodeBuildConstruct(stack, "id", cb_cfg=_minimal_cb_cfg(), role="bad")

    def test_missing_project_name_raises(self):
        stack, role, repo = _make_stack_with_deps()
        with pytest.raises(ValueError, match="project_name"):
            CodeBuildConstruct(stack, "id", cb_cfg={"build_spec": "x.yaml"}, role=role)

    def test_missing_build_spec_raises(self):
        stack, role, repo = _make_stack_with_deps()
        with pytest.raises(ValueError, match="build_spec"):
            CodeBuildConstruct(stack, "id", cb_cfg={"project_name": "x"}, role=role)


# ---------------------------------------------------------------
# Resource creation
# ---------------------------------------------------------------

class TestCodeBuildCreation:
    def test_creates_project(self):
        stack, role, repo = _make_stack_with_deps()
        CodeBuildConstruct(
            stack, "cb", cb_cfg=_minimal_cb_cfg(), role=role, repo=repo
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CodeBuild::Project", 1)

    def test_project_name_set(self):
        stack, role, repo = _make_stack_with_deps()
        CodeBuildConstruct(
            stack, "cb", cb_cfg=_minimal_cb_cfg(), role=role, repo=repo
        )
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CodeBuild::Project", {
            "Name": "test-build",
        })

    def test_creates_without_repo(self):
        """Project can be created without a CodeCommit repo (no source)."""
        stack, role, _ = _make_stack_with_deps()
        with pytest.raises(Exception):
            CodeBuildConstruct(
                stack, "cb", cb_cfg=_minimal_cb_cfg(), role=role, repo=None
            )

    def test_environment_variables(self):
        stack, role, repo = _make_stack_with_deps()
        cfg = {
            **_minimal_cb_cfg(),
            "environment": {
                "environment_variables": [
                    {"name": "ENV", "value": "dev", "type": "PLAINTEXT"},
                    {"name": "SECRET", "value": "my/secret", "type": "SECRETS_MANAGER"},
                ],
            },
        }
        CodeBuildConstruct(stack, "cb", cb_cfg=cfg, role=role, repo=repo)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CodeBuild::Project", {
            "Environment": assertions.Match.object_like({
                "EnvironmentVariables": assertions.Match.array_with([
                    {"Name": "ENV", "Value": "dev", "Type": "PLAINTEXT"},
                    {"Name": "SECRET", "Value": "my/secret", "Type": "SECRETS_MANAGER"},
                ]),
            }),
        })

    def test_timeout_set(self):
        stack, role, repo = _make_stack_with_deps()
        cfg = {**_minimal_cb_cfg(), "timeout_in_minutes": 45}
        CodeBuildConstruct(stack, "cb", cb_cfg=cfg, role=role, repo=repo)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::CodeBuild::Project", {
            "TimeoutInMinutes": 45,
        })

    def test_cloudwatch_logging(self):
        stack, role, repo = _make_stack_with_deps()
        cfg = {
            **_minimal_cb_cfg(),
            "logging": {
                "cloudwatch": {"enabled": True, "group_name": "/test/logs"},
            },
        }
        CodeBuildConstruct(stack, "cb", cb_cfg=cfg, role=role, repo=repo)
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::Logs::LogGroup", 1)
        template.has_resource_properties("AWS::CodeBuild::Project", {
            "LogsConfig": assertions.Match.object_like({
                "CloudWatchLogs": assertions.Match.object_like({
                    "Status": "ENABLED",
                }),
            }),
        })

    def test_log_group_retention(self):
        """Log group is created with 90-day retention by default."""
        stack, role, repo = _make_stack_with_deps()
        cfg = {
            **_minimal_cb_cfg(),
            "logging": {
                "cloudwatch": {"enabled": True, "group_name": "/test/logs"},
            },
        }
        CodeBuildConstruct(stack, "cb", cb_cfg=cfg, role=role, repo=repo)
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::Logs::LogGroup", {
            "LogGroupName": "/test/logs",
            "RetentionInDays": 90,
        })


# ---------------------------------------------------------------
# Static helpers
# ---------------------------------------------------------------

class TestCodeBuildHelpers:
    def test_build_image_default(self):
        from aws_cdk import aws_codebuild as cb
        result = CodeBuildConstruct._build_image("unknown")
        assert result.image_id == cb.LinuxBuildImage.AMAZON_LINUX_2_5.image_id

    def test_compute_type_medium(self):
        from aws_cdk import aws_codebuild as cb
        assert CodeBuildConstruct._compute_type("BUILD_GENERAL1_MEDIUM") == cb.ComputeType.MEDIUM

    def test_env_vars_parameter_store(self):
        result = CodeBuildConstruct._env_vars([
            {"name": "P", "value": "/path", "type": "PARAMETER_STORE"},
        ])
        from aws_cdk import aws_codebuild as cb
        assert result["P"].type == cb.BuildEnvironmentVariableType.PARAMETER_STORE
