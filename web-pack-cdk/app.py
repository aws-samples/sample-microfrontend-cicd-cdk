#!/usr/bin/env python3
"""CDK app entry point.

Reads the environment config JSON and creates:
  1. A shared-infra stack (S3 + CloudFront) — shared across microservices
  2. One frontend-microservice stack per entry in the ``microservices`` array
"""

import json
import os

import aws_cdk as cdk
from aws_cdk import Aws
import cdk_nag

from web_pack_cdk.stacks.shared_stack import SharedInfraStack
from web_pack_cdk.stacks.microservice_stack import FrontendMicroserviceStack

app = cdk.App()

# Read environment from CDK context: cdk synth -c env=dev
env_name = app.node.try_get_context("env") or "dev"
config_path = os.path.join(os.path.dirname(__file__), "config", f"{env_name}.json")

with open(config_path, "r") as f:
    raw_config = json.load(f)

# Resolve {env} placeholder with the actual environment name.
# This is a plain string substitution (not a CDK token) so it happens
# before the config reaches the stacks.
config_str = json.dumps(raw_config).replace("{env}", env_name)
config = json.loads(config_str)

branch = config.get("branch", env_name)

# --- Mandatory tags applied to all stacks and resources ---
cdk.Tags.of(app).add("Environment", env_name)
cdk.Tags.of(app).add("Application", "microfrontend")

# --- Shared infrastructure (S3 + CloudFront) ---
shared_stack = SharedInfraStack(
    app,
    f"{env_name}-shared-infra",
    shared_cfg=config.get("shared_infrastructure", {}),
    # env=cdk.Environment(account="123456789012", region="us-east-1"),
)

# --- One stack per microservice ---
for ms_cfg in config.get("microservices", []):
    ms_name = ms_cfg["name"]

    # Build distribution ARNs from the shared stack's distribution_map
    distribution_arns = [
        f"arn:aws:cloudfront::{Aws.ACCOUNT_ID}:distribution/{dist.distribution_id}"
        for dist in shared_stack.distribution_map.values()
    ]

    ms_stack = FrontendMicroserviceStack(
        app,
        f"{env_name}-frontend-microservice-{ms_name}",
        ms_cfg=ms_cfg,
        env_name=env_name,
        branch=branch,
        bucket_map=shared_stack.bucket_map,
        kms_key=shared_stack.kms_key,
        distribution_arns=distribution_arns,
        distribution_map=shared_stack.distribution_map,
        # env=cdk.Environment(account="123456789012", region="us-east-1"),
    )
    ms_stack.add_dependency(shared_stack)

cdk.Aspects.of(app).add(cdk_nag.AwsSolutionsChecks(verbose=True))
app.synth()
