"""Tests for web_pack_cdk.constants — IAM action constants."""

from web_pack_cdk.constants import (
    CLOUDFRONT_INVALIDATION,
    CLOUDWATCH_LOGS_WRITE,
    CODEBUILD_PIPELINE_TRIGGER,
    CODECOMMIT_PIPELINE_SOURCE,
    CODEPIPELINE_EVENTBRIDGE_TRIGGER,
    S3_READ,
    S3_READ_WRITE,
    S3_WRITE,
)


class TestConstants:
    """Verify constants are lists of valid IAM action strings."""

    def test_s3_read_is_list(self):
        assert isinstance(S3_READ, list)
        assert all(a.startswith("s3:") for a in S3_READ)

    def test_s3_write_is_list(self):
        assert isinstance(S3_WRITE, list)
        assert all(a.startswith("s3:") for a in S3_WRITE)

    def test_s3_read_write_combines(self):
        assert set(S3_READ_WRITE) == set(S3_READ + S3_WRITE)

    def test_codecommit_actions(self):
        assert isinstance(CODECOMMIT_PIPELINE_SOURCE, list)
        assert len(CODECOMMIT_PIPELINE_SOURCE) == 5
        assert all(a.startswith("codecommit:") for a in CODECOMMIT_PIPELINE_SOURCE)

    def test_codebuild_actions(self):
        assert isinstance(CODEBUILD_PIPELINE_TRIGGER, list)
        assert "codebuild:StartBuild" in CODEBUILD_PIPELINE_TRIGGER

    def test_codepipeline_actions(self):
        assert isinstance(CODEPIPELINE_EVENTBRIDGE_TRIGGER, list)
        assert "codepipeline:StartPipelineExecution" in CODEPIPELINE_EVENTBRIDGE_TRIGGER

    def test_cloudfront_actions(self):
        assert isinstance(CLOUDFRONT_INVALIDATION, list)
        assert "cloudfront:CreateInvalidation" in CLOUDFRONT_INVALIDATION

    def test_cloudwatch_actions(self):
        assert isinstance(CLOUDWATCH_LOGS_WRITE, list)
        assert "logs:CreateLogGroup" in CLOUDWATCH_LOGS_WRITE
        assert len(CLOUDWATCH_LOGS_WRITE) == 3
