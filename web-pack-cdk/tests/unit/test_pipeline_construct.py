"""Tests for web_pack_cdk.constructs.pipeline_construct."""

import pytest
import aws_cdk as cdk
import aws_cdk.assertions as assertions
from aws_cdk import (
    aws_codebuild as codebuild,
    aws_codecommit as codecommit,
    aws_iam as iam,
    aws_s3 as s3,
)

from web_pack_cdk.constructs.pipeline_construct import PipelineConstruct


def _make_deps():
    stack = cdk.Stack(cdk.App(), "TestStack")
    role = iam.Role(stack, "Role", assumed_by=iam.ServicePrincipal("codepipeline.amazonaws.com"))
    repo = codecommit.Repository(stack, "Repo", repository_name="test-repo")
    cb_role = iam.Role(stack, "CBRole", assumed_by=iam.ServicePrincipal("codebuild.amazonaws.com"))
    build_project = codebuild.Project(
        stack, "Build", project_name="test-build", role=cb_role,
        source=codebuild.Source.code_commit(repository=repo),
        build_spec=codebuild.BuildSpec.from_source_filename("buildspec.yaml"),
    )
    bucket = s3.Bucket(stack, "Bucket")
    return (
        stack, role,
        {"test-repo": repo},
        {"test-build": build_project},
        {"deploy-bucket": bucket},
    )


def _minimal_pl_cfg() -> dict:
    return {
        "pipeline_name": "test-pipeline",
        "stages": [
            {
                "stage_name": "Source",
                "actions": [{
                    "action_name": "Source",
                    "provider": "CodeCommit",
                    "codecommit_repo_ref": "test-repo",
                    "output_artifact": "SourceOutput",
                }],
            },
            {
                "stage_name": "Build",
                "actions": [{
                    "action_name": "Build",
                    "provider": "CodeBuild",
                    "codebuild_project_ref": "test-build",
                    "input_artifact": "SourceOutput",
                    "output_artifact": "BuildOutput",
                    "run_order": 1,
                }],
            },
        ],
    }


# ---------------------------------------------------------------
# Validation
# ---------------------------------------------------------------

class TestPipelineValidation:
    def test_pl_cfg_not_dict_raises(self):
        stack, role, rm, bpm, bm = _make_deps()
        with pytest.raises(TypeError, match="pl_cfg must be a dict"):
            PipelineConstruct(
                stack, "id", pl_cfg="bad", pipeline_role=role,
                repo_map=rm, build_project_map=bpm, bucket_map=bm,
                branch="dev", env_name="dev",
            )

    def test_role_not_iam_role_raises(self):
        stack, _, rm, bpm, bm = _make_deps()
        with pytest.raises(TypeError, match="pipeline_role must be an iam.Role"):
            PipelineConstruct(
                stack, "id", pl_cfg=_minimal_pl_cfg(), pipeline_role="bad",
                repo_map=rm, build_project_map=bpm, bucket_map=bm,
                branch="dev", env_name="dev",
            )

    def test_missing_pipeline_name_raises(self):
        stack, role, rm, bpm, bm = _make_deps()
        with pytest.raises(ValueError, match="pipeline_name"):
            PipelineConstruct(
                stack, "id", pl_cfg={"stages": [{"stage_name": "S", "actions": []}]},
                pipeline_role=role, repo_map=rm, build_project_map=bpm,
                bucket_map=bm, branch="dev", env_name="dev",
            )

    def test_empty_stages_raises(self):
        stack, role, rm, bpm, bm = _make_deps()
        with pytest.raises(ValueError, match="non-empty 'stages'"):
            PipelineConstruct(
                stack, "id", pl_cfg={"pipeline_name": "p", "stages": []},
                pipeline_role=role, repo_map=rm, build_project_map=bpm,
                bucket_map=bm, branch="dev", env_name="dev",
            )

    def test_empty_branch_raises(self):
        stack, role, rm, bpm, bm = _make_deps()
        with pytest.raises(ValueError, match="branch must be a non-empty"):
            PipelineConstruct(
                stack, "id", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
                repo_map=rm, build_project_map=bpm, bucket_map=bm,
                branch="", env_name="dev",
            )

    def test_empty_env_name_raises(self):
        stack, role, rm, bpm, bm = _make_deps()
        with pytest.raises(ValueError, match="env_name must be a non-empty"):
            PipelineConstruct(
                stack, "id", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
                repo_map=rm, build_project_map=bpm, bucket_map=bm,
                branch="dev", env_name="",
            )

    def test_dict_args_validated(self):
        stack, role, _, bpm, bm = _make_deps()
        with pytest.raises(TypeError, match="repo_map must be a dict"):
            PipelineConstruct(
                stack, "id", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
                repo_map="bad", build_project_map=bpm, bucket_map=bm,
                branch="dev", env_name="dev",
            )


# ---------------------------------------------------------------
# Resource creation
# ---------------------------------------------------------------

class TestPipelineCreation:
    def test_creates_pipeline(self):
        stack, role, rm, bpm, bm = _make_deps()
        PipelineConstruct(
            stack, "pl", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
            repo_map=rm, build_project_map=bpm, bucket_map=bm,
            branch="dev", env_name="dev",
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CodePipeline::Pipeline", 1)

    def test_creates_eventbridge_rule(self):
        stack, role, rm, bpm, bm = _make_deps()
        PipelineConstruct(
            stack, "pl", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
            repo_map=rm, build_project_map=bpm, bucket_map=bm,
            branch="dev", env_name="dev",
        )
        template = assertions.Template.from_stack(stack)
        # Exactly 1 rule: CodeCommitTrigger.NONE avoids a second, redundant
        # auto-created rule; only our explicit construct creates one.
        template.resource_count_is("AWS::Events::Rule", 1)
        template.has_resource_properties("AWS::Events::Rule", {
            "EventPattern": assertions.Match.object_like({
                "source": ["aws.codecommit"],
                "detail": assertions.Match.object_like({
                    "referenceName": ["dev"],
                }),
            }),
        })

    def test_eventbridge_role_created(self):
        stack, role, rm, bpm, bm = _make_deps()
        PipelineConstruct(
            stack, "pl", pl_cfg=_minimal_pl_cfg(), pipeline_role=role,
            repo_map=rm, build_project_map=bpm, bucket_map=bm,
            branch="main", env_name="prod",
        )
        template = assertions.Template.from_stack(stack)
        template.has_resource_properties("AWS::IAM::Role", {
            "RoleName": "sfc-eb-trigger-test-pipeline",
            "AssumeRolePolicyDocument": assertions.Match.object_like({
                "Statement": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "Principal": {"Service": "events.amazonaws.com"},
                    }),
                ]),
            }),
        })

    def test_pipeline_with_all_action_types(self):
        stack, role, rm, bpm, bm = _make_deps()
        cfg = {
            "pipeline_name": "full-pipeline",
            "stages": [
                {"stage_name": "Source", "actions": [{
                    "action_name": "Src", "provider": "CodeCommit",
                    "codecommit_repo_ref": "test-repo",
                    "output_artifact": "SourceOutput",
                }]},
                {"stage_name": "Build", "actions": [{
                    "action_name": "Build", "provider": "CodeBuild",
                    "codebuild_project_ref": "test-build",
                    "input_artifact": "SourceOutput",
                    "output_artifact": "BuildOutput", "run_order": 1,
                }]},
                {"stage_name": "Approve", "actions": [{
                    "action_name": "Approve", "provider": "Manual",
                    "custom_data": "Please approve",
                }]},
                {"stage_name": "Deploy", "actions": [{
                    "action_name": "Deploy", "provider": "S3",
                    "input_artifact": "BuildOutput",
                    "s3_bucket_ref": "deploy-bucket",
                    "extract": True, "run_order": 1,
                }]},
            ],
        }
        PipelineConstruct(
            stack, "pl", pl_cfg=cfg, pipeline_role=role,
            repo_map=rm, build_project_map=bpm, bucket_map=bm,
            branch="dev", env_name="dev",
        )
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CodePipeline::Pipeline", 1)

    def test_unknown_provider_skipped(self):
        stack, role, rm, bpm, bm = _make_deps()
        cfg = {
            "pipeline_name": "p",
            "stages": [
                {"stage_name": "Source", "actions": [{
                    "action_name": "Src", "provider": "CodeCommit",
                    "codecommit_repo_ref": "test-repo",
                    "output_artifact": "SourceOutput",
                }]},
                {"stage_name": "Unknown", "actions": [{
                    "action_name": "X", "provider": "UnknownProvider",
                }]},
            ],
        }
        # Should not raise — unknown provider returns None and is filtered
        PipelineConstruct(
            stack, "pl", pl_cfg=cfg, pipeline_role=role,
            repo_map=rm, build_project_map=bpm, bucket_map=bm,
            branch="dev", env_name="dev",
        )
