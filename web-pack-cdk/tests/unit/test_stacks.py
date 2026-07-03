"""Tests for SharedInfraStack and FrontendMicroserviceStack."""

import json
import pytest
import aws_cdk as cdk
import aws_cdk.assertions as assertions

from web_pack_cdk.stacks.shared_stack import SharedInfraStack
from web_pack_cdk.stacks.microservice_stack import FrontendMicroserviceStack


# ---------------------------------------------------------------
# Fixtures — load the real dev.json config
# ---------------------------------------------------------------

def _load_config() -> dict:
    import os
    config_path = os.path.join(os.path.dirname(__file__), "..", "..", "config", "dev.json")
    with open(config_path) as f:
        raw = f.read()
    # Resolve {env} the same way app.py does
    env_name = json.loads(raw).get("environment", "dev")
    resolved = raw.replace("{env}", env_name)
    return json.loads(resolved)


def _make_shared_stack(config: dict | None = None):
    if config is None:
        config = _load_config()
    app = cdk.App()
    return SharedInfraStack(
        app, "test-shared-infra",
        shared_cfg=config.get("shared_infrastructure", {}),
    )


def _make_ms_stack(shared_stack: SharedInfraStack, config: dict | None = None):
    if config is None:
        config = _load_config()
    ms_cfg = config["microservices"][1]
    return FrontendMicroserviceStack(
        shared_stack.node.root, "test-ms",
        ms_cfg=ms_cfg,
        env_name=config["environment"],
        branch=config["branch"],
        bucket_map=shared_stack.bucket_map,
    )


# ---------------------------------------------------------------
# SharedInfraStack validation
# ---------------------------------------------------------------

class TestSharedInfraValidation:
    def test_shared_cfg_not_dict_raises(self):
        with pytest.raises(TypeError, match="shared_cfg must be a dict"):
            SharedInfraStack(cdk.App(), "id", shared_cfg="bad")


# ---------------------------------------------------------------
# SharedInfraStack resources
# ---------------------------------------------------------------

class TestSharedInfraStack:
    def test_creates_s3_buckets(self):
        stack = _make_shared_stack()
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::S3::Bucket", 3)

    def test_creates_cloudfront_distribution(self):
        stack = _make_shared_stack()
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CloudFront::Distribution", 1)

    def test_creates_oac(self):
        stack = _make_shared_stack()
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::CloudFront::OriginAccessControl", 2)

    def test_bucket_map_populated(self):
        stack = _make_shared_stack()
        assert len(stack.bucket_map) == 3

    def test_distribution_map_populated(self):
        stack = _make_shared_stack()
        assert len(stack.distribution_map) == 1

    def test_empty_config_creates_nothing(self):
        stack = SharedInfraStack(cdk.App(), "empty", shared_cfg={})
        template = assertions.Template.from_stack(stack)
        template.resource_count_is("AWS::S3::Bucket", 0)
        template.resource_count_is("AWS::CloudFront::Distribution", 0)


# ---------------------------------------------------------------
# FrontendMicroserviceStack validation
# ---------------------------------------------------------------

class TestMicroserviceValidation:
    def test_ms_cfg_not_dict_raises(self):
        with pytest.raises(TypeError, match="ms_cfg must be a dict"):
            FrontendMicroserviceStack(
                cdk.App(), "id", ms_cfg="bad",
                env_name="dev", branch="dev", bucket_map={},
            )

    def test_bucket_map_not_dict_raises(self):
        with pytest.raises(TypeError, match="bucket_map must be a dict"):
            FrontendMicroserviceStack(
                cdk.App(), "id",
                ms_cfg={"name": "test"},
                env_name="dev", branch="dev", bucket_map="bad",
            )

    def test_missing_name_raises(self):
        with pytest.raises(ValueError, match="'name' key"):
            FrontendMicroserviceStack(
                cdk.App(), "id", ms_cfg={},
                env_name="dev", branch="dev", bucket_map={},
            )

    def test_empty_env_name_raises(self):
        with pytest.raises(ValueError, match="env_name must be a non-empty"):
            FrontendMicroserviceStack(
                cdk.App(), "id", ms_cfg={"name": "t"},
                env_name="", branch="dev", bucket_map={},
            )

    def test_empty_branch_raises(self):
        with pytest.raises(ValueError, match="branch must be a non-empty"):
            FrontendMicroserviceStack(
                cdk.App(), "id", ms_cfg={"name": "t"},
                env_name="dev", branch="", bucket_map={},
            )


# ---------------------------------------------------------------
# FrontendMicroserviceStack resources
# ---------------------------------------------------------------

class TestMicroserviceStack:
    def test_creates_codecommit_repo(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.resource_count_is("AWS::CodeCommit::Repository", 1)

    def test_imports_existing_repo_when_create_new_false(self):
        """When create_new is false, no CodeCommit resource is created."""
        config = _load_config()
        config["microservices"][1]["codecommit_configurations"] = [
            {
                "repository_name": "existing-repo",
                "create_new": False,
            }
        ]
        # Remove pipeline stages that reference the old repo name
        config["microservices"][1]["codepipeline_configurations"][0]["stages"][0]["actions"][0][
            "codecommit_repo_ref"
        ] = "existing-repo"
        shared = _make_shared_stack(config)
        ms = _make_ms_stack(shared, config)
        template = assertions.Template.from_stack(ms)
        template.resource_count_is("AWS::CodeCommit::Repository", 0)

    def test_create_new_defaults_to_true(self):
        """When create_new is omitted, a new repo is created."""
        config = _load_config()
        # Remove the create_new key to test the default
        for repo_cfg in config["microservices"][1]["codecommit_configurations"]:
            repo_cfg.pop("create_new", None)
        shared = _make_shared_stack(config)
        ms = _make_ms_stack(shared, config)
        template = assertions.Template.from_stack(ms)
        template.resource_count_is("AWS::CodeCommit::Repository", 1)

    def test_creates_codebuild_projects(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.resource_count_is("AWS::CodeBuild::Project", 3)

    def test_creates_pipeline(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.resource_count_is("AWS::CodePipeline::Pipeline", 1)

    def test_creates_eventbridge_rules(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        # Exactly 1 rule: CodeCommitTrigger.NONE avoids a second, redundant
        # auto-created rule; only our explicit construct creates one.
        template.resource_count_is("AWS::Events::Rule", 1)

    def test_codebuild_role_name(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.has_resource_properties("AWS::IAM::Role", {
            "RoleName": "dev-sfc-shell-codebuild-build-test-role",
        })

    def test_codebuild_deploy_role_name(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.has_resource_properties("AWS::IAM::Role", {
            "RoleName": "dev-sfc-shell-codebuild-deploy-role",
        })

    def test_pipeline_role_name(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.has_resource_properties("AWS::IAM::Role", {
            "RoleName": "dev-sfc-shell-pipeline-role",
        })

    def test_codebuild_build_test_role_has_scoped_s3(self):
        """Build/test role should have S3 access scoped to artifact bucket, not *."""
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        # The grant_read_write produces scoped ARN resources, not "*"
        policies = template.to_json()["Resources"]
        for lid, res in policies.items():
            if res["Type"] != "AWS::IAM::Policy":
                continue
            # Find the policy attached to the build-test role
            roles = [r.get("Ref", "") for r in res["Properties"].get("Roles", [])]
            if not any("codebuildbuildtestrole" in r.lower() for r in roles):
                continue
            stmts = res["Properties"]["PolicyDocument"]["Statement"]
            s3_stmts = [s for s in stmts if any(
                a.startswith("s3:") for a in (s.get("Action") if isinstance(s.get("Action"), list) else [s.get("Action", "")])
            )]
            for s in s3_stmts:
                resource = s.get("Resource", "*")
                assert resource != "*", "Build/test role S3 should be scoped, not *"

    def test_codebuild_deploy_role_has_cloudfront_invalidation(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.has_resource_properties("AWS::IAM::Policy", {
            "PolicyDocument": assertions.Match.object_like({
                "Statement": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "Action": assertions.Match.array_with([
                            "cloudfront:CreateInvalidation",
                        ]),
                    }),
                ]),
            }),
        })

    def test_pipeline_role_scoped_to_repo_arns(self):
        """Pipeline role CodeCommit actions should be scoped to repo ARNs, not *."""
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        policies = template.to_json()["Resources"]
        for lid, res in policies.items():
            if res["Type"] != "AWS::IAM::Policy":
                continue
            roles = [r.get("Ref", "") for r in res["Properties"].get("Roles", [])]
            if not any("pipelinerole" in r.lower() for r in roles):
                continue
            stmts = res["Properties"]["PolicyDocument"]["Statement"]
            cc_stmts = [s for s in stmts if any(
                a.startswith("codecommit:") for a in (s.get("Action") if isinstance(s.get("Action"), list) else [s.get("Action", "")])
            )]
            for s in cc_stmts:
                resource = s.get("Resource", "*")
                assert resource != "*", "Pipeline role CodeCommit should be scoped, not *"

    def test_eventbridge_listens_to_correct_branch(self):
        shared = _make_shared_stack()
        ms = _make_ms_stack(shared)
        template = assertions.Template.from_stack(ms)
        template.has_resource_properties("AWS::Events::Rule", {
            "EventPattern": assertions.Match.object_like({
                "detail": assertions.Match.object_like({
                    "referenceName": ["dev"],
                }),
            }),
        })
