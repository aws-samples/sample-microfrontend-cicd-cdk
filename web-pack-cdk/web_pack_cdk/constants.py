"""IAM action constants used across CDK stacks.

Plain module-level constants — no classes. Each constant is a list of IAM
action strings ready to be passed directly to PolicyStatement(actions=...).
"""

# ---------------------------------------------------------------------------
# S3
# ---------------------------------------------------------------------------
S3_READ = ["s3:GetObject*", "s3:GetBucket*", "s3:List*"]
S3_WRITE = ["s3:PutObject*"]
S3_READ_WRITE = S3_READ + S3_WRITE

# ---------------------------------------------------------------------------
# CodeCommit
# ---------------------------------------------------------------------------
CODECOMMIT_PIPELINE_SOURCE = [
    "codecommit:GetBranch",
    "codecommit:GetCommit",
    "codecommit:UploadArchive",
    "codecommit:GetUploadArchiveStatus",
    "codecommit:CancelUploadArchive",
]

# ---------------------------------------------------------------------------
# CodeBuild
# ---------------------------------------------------------------------------
CODEBUILD_PIPELINE_TRIGGER = [
    "codebuild:BatchGetBuilds",
    "codebuild:StartBuild",
]

# ---------------------------------------------------------------------------
# CodePipeline
# ---------------------------------------------------------------------------
CODEPIPELINE_EVENTBRIDGE_TRIGGER = [
    "codepipeline:StartPipelineExecution",
]

# ---------------------------------------------------------------------------
# CloudFront
# ---------------------------------------------------------------------------
CLOUDFRONT_INVALIDATION = [
    "cloudfront:CreateInvalidation",
    "cloudfront:GetInvalidation",
]

# ---------------------------------------------------------------------------
# CloudWatch Logs
# ---------------------------------------------------------------------------
CLOUDWATCH_LOGS_WRITE = [
    "logs:CreateLogGroup",
    "logs:CreateLogStream",
    "logs:PutLogEvents",
]

# ---------------------------------------------------------------------------
# KMS
# ---------------------------------------------------------------------------
KMS_ENCRYPT_DECRYPT = [
    "kms:Encrypt",
    "kms:Decrypt",
    "kms:ReEncrypt*",
    "kms:GenerateDataKey*",
    "kms:DescribeKey",
]

# ---------------------------------------------------------------------------
# SSM Parameter Store
# ---------------------------------------------------------------------------
SSM_GET_PARAMETER = [
    "ssm:GetParameter",
    "ssm:GetParameters",
]
