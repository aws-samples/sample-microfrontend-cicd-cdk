# Webpack APG Content — CDK Infrastructure

AWS CDK (Python) project that provisions the shared hosting infrastructure and per-microservice CI/CD pipelines for a micro-frontend application platform using Module Federation (Webpack).

## What This Code Does

This CDK application deploys two categories of AWS CloudFormation stacks:

1. **Shared Infrastructure Stack** (`{env}-shared-infra`) — Creates the foundational resources shared across all frontend microservices:
   - KMS key for encryption (S3, CloudWatch Logs, CloudFront)
   - S3 bucket for centralized logging (access logs, CloudFront logs)
   - S3 bucket for CDK/pipeline artifacts
   - S3 bucket for web assets (static frontend bundles)
   - CloudFront distribution with Origin Access Control (OAC) for serving the web assets over HTTPS

2. **Frontend Microservice Stacks** (`{env}-frontend-microservice-{name}`) — Creates a full CI/CD pipeline per microservice:
   - CodeCommit repository (source code)
   - IAM roles (least-privilege for CodeBuild, CodePipeline, EventBridge)
   - CodeBuild projects (build, test, deploy)
   - CodePipeline (Source → Build+Test → Manual Approval → S3 Deploy → PostDeploy)
   - EventBridge rule (auto-triggers pipeline on branch push)

### Microservices Configured (dev)

| Microservice | CodeCommit Repo | Purpose |
|---|---|---|
| infrastructure | `webpack-infrastructure-repo` | This CDK IaC code — self-deploying pipeline |
| shell | `shell-repo` | Shell/host application (Module Federation host) |
| tasks | `tasks-repo` | Tasks micro-frontend (remote module) |
| analytics | `analytics-repo` | Analytics micro-frontend (remote module) |

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  {env}-shared-infra                                      │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │ KMS Key  │  │  S3 Buckets  │  │  CloudFront       │  │
│  │ (shared) │  │  - logging   │  │  Distribution     │  │
│  │          │  │  - artifacts │  │  + OAC (sigv4)    │  │
│  │          │  │  - web-assets│  │                   │  │
│  └──────────┘  └──────────────┘  └───────────────────┘  │
└──────────────────────────┬──────────────────────────────┘
                           │ cross-stack exports (bucket ARNs, KMS, CF dist ID)
┌──────────────────────────▼──────────────────────────────┐
│  {env}-frontend-microservice-{name}  (one per service)   │
│  ┌────────────┐  ┌────────────┐  ┌──────────────┐       │
│  │ CodeCommit │  │  CodeBuild │  │ CodePipeline │       │
│  │ Repository │  │  - build   │  │ Source →     │       │
│  └─────┬──────┘  │  - test    │  │ Build+Test → │       │
│        │         │  - deploy  │  │ Approval →   │       │
│        │         └────────────┘  │ S3 Deploy →  │       │
│  ┌─────▼──────┐                  │ PostDeploy   │       │
│  │ EventBridge│──────────────────│              │       │
│  │ Rule       │  triggers on     └──────────────┘       │
│  │ (branch)   │  branch push                            │
│  └────────────┘                                         │
└─────────────────────────────────────────────────────────┘
```

## Pipeline Flow

```
CodeCommit Push (dev branch)
        │
        ▼
   EventBridge Rule
        │
        ▼
┌─ CodePipeline ──────────────────────────────────────────┐
│                                                          │
│  1. Source        → Pull from CodeCommit                 │
│  2. BuildAndTest  → Build + Test (parallel CodeBuild)   │
│  3. Approval      → Manual approval gate                │
│  4. Deploy        → Extract artifacts to S3 web bucket  │
│  5. PostDeploy    → CloudFront cache invalidation       │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

## Project Structure

```
.
├── app.py                          # CDK app entry point
├── cdk.json                        # CDK toolkit configuration
├── config/
│   └── dev.json                    # Environment config (dev)
├── build-buildspec.yaml            # CodeBuild: synthesize CDK templates
├── test-buildspec.yaml             # CodeBuild: unit tests + ASH security scan
├── deploy-buildspec.yaml           # CodeBuild: deploy stacks + CF invalidation
├── requirements.txt                # Python runtime dependencies
├── requirements-dev.txt            # Python dev/test dependencies
├── web_pack_cdk/
│   ├── constants.py                # IAM action constants
│   ├── utils.py                    # Placeholder resolution utilities
│   ├── constructs/
│   │   ├── s3_construct.py         # S3 bucket construct
│   │   ├── cloudfront_construct.py # CloudFront + OAC construct
│   │   ├── codebuild_construct.py  # CodeBuild project construct
│   │   └── pipeline_construct.py   # CodePipeline + EventBridge construct
│   └── stacks/
│       ├── shared_stack.py         # SharedInfraStack (S3 + KMS + CloudFront)
│       └── microservice_stack.py   # FrontendMicroserviceStack (CI/CD)
├── tests/
│   └── unit/
│       ├── test_stacks.py
│       ├── test_s3_construct.py
│       ├── test_cloudfront_construct.py
│       ├── test_codebuild_construct.py
│       ├── test_pipeline_construct.py
│       ├── test_constants.py
│       └── test_utils.py
└── examples/
    └── full-config-reference.json  # Complete config reference
```

## Buildspec Files

These buildspec files are used by the **infrastructure** microservice pipeline (this repo). Frontend microservice repos (shell, tasks, analytics) have their own buildspecs.

| File | Stage | What It Does |
|---|---|---|
| `build-buildspec.yaml` | Build | Installs CDK + Python deps, runs `cdk synth` to produce CloudFormation templates |
| `test-buildspec.yaml` | Test | Runs `pytest` unit tests, `cdk diff`, and ASH (Automated Security Helper) security scan |
| `deploy-buildspec.yaml` | PostDeploy | Runs `cdk deploy --all` and invalidates CloudFront cache |

## Prerequisites

- Python 3.14+
- Node.js 24+ (required by CDK CLI)
- AWS CDK CLI v2 (`npm install -g aws-cdk`)
- AWS credentials configured (`aws configure` or environment variables)
- CDK bootstrap completed in the target account/region

## Initial Setup

```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# (Optional) Install dev dependencies for testing
pip install -r requirements-dev.txt
```

---

## Deployment Guide

### Important: First-Time Manual Deployment

Since this project creates the CodeCommit repositories and CI/CD pipelines themselves, there is a **chicken-and-egg problem** on the very first deployment:

- There is no CodeCommit repo yet → no pipeline exists → no automated deployment possible.
- You **must deploy manually the first time** using the CDK CLI from your local machine.

Once the initial deployment completes, the pipelines and CodeCommit repos will exist. After that, pushing code to the repos will trigger the pipelines automatically.

---

### Step 1: Bootstrap CDK (first time per account/region)

```bash
cdk bootstrap -c env=dev
```

This creates the CDKToolkit stack with an S3 bucket and IAM roles that CDK needs for deployments.

### Step 2: Review what will be deployed

```bash
# List all stacks
cdk ls -c env=dev

# Synthesize CloudFormation templates (inspect in cdk.out/)
cdk synth -c env=dev

# Show a diff against what's currently deployed (if anything)
cdk diff -c env=dev
```

### Step 3: Deploy all stacks (manual, first time)

```bash
cdk deploy --all -c env=dev
```

This will deploy in dependency order:
1. `dev-shared-infra` — KMS key, S3 buckets, CloudFront distribution
2. `dev-frontend-microservice-infrastructure` — Pipeline for this CDK repo
3. `dev-frontend-microservice-shell` — Pipeline for the shell app
4. `dev-frontend-microservice-tasks` — Pipeline for the tasks app
5. `dev-frontend-microservice-analytics` — Pipeline for the analytics app

You will be prompted to approve IAM changes. Use `--require-approval never` to skip (not recommended for first deploy).

### Step 4: Push this code to the infrastructure CodeCommit repo

After the initial deploy, a CodeCommit repo named `webpack-infrastructure-repo` exists. Push this codebase there:

```bash
# Add the CodeCommit remote
git remote add codecommit https://git-codecommit.<REGION>.amazonaws.com/v1/repos/webpack-infrastructure-repo

# Push the dev branch
git push codecommit dev
```

From this point on, any push to the `dev` branch of `webpack-infrastructure-repo` will automatically trigger the infrastructure pipeline (Build → Test → Approval → Deploy).

### Step 5: Push frontend microservice code to their repos

Each frontend microservice has its own CodeCommit repo. Push the respective source code:

```bash
# Shell app
git remote add codecommit https://git-codecommit.<REGION>.amazonaws.com/v1/repos/shell-repo
git push codecommit dev

# Tasks app (from tasks repo)
git remote add codecommit https://git-codecommit.<REGION>.amazonaws.com/v1/repos/tasks-repo
git push codecommit dev

# Analytics app (from analytics repo)
git remote add codecommit https://git-codecommit.<REGION>.amazonaws.com/v1/repos/analytics-repo
git push codecommit dev
```

Each push triggers the respective microservice pipeline.

### Step 6: Approve deployments

Each pipeline has a **Manual Approval** stage between Build+Test and Deploy. Go to the AWS CodePipeline console and approve after reviewing the build/test results.

---

## Deploy to Other Environments

Create a new config file (e.g. `config/prod.json`) with `"environment": "prod"` and `"branch": "main"`, then:

```bash
cdk deploy --all -c env=prod
```

### Branch-to-Environment Mapping

| Environment | Branch | Config File |
|---|---|---|
| dev | `dev` | `config/dev.json` |
| staging | `staging` | `config/staging.json` (create as needed) |
| prod | `main` | `config/prod.json` (create as needed) |

Only `config/dev.json` ships with this repo; the staging and prod rows show the suggested convention.

---

## Day-to-Day Operations

### Deploy a specific stack only

```bash
# Shared infrastructure only
cdk deploy dev-shared-infra -c env=dev

# A specific microservice pipeline only
cdk deploy dev-frontend-microservice-shell -c env=dev
```

### Compare changes before deploying

```bash
cdk diff --all -c env=dev
```

### Destroy stacks

```bash
cdk destroy --all -c env=dev
```

> **Note:** S3 buckets and KMS keys have `RemovalPolicy.RETAIN` and will NOT be deleted by `cdk destroy`. Delete them manually from the AWS console if needed.

---

## Adding a New Microservice

1. Add a new object to the `microservices` array in `config/dev.json`
2. Run `cdk deploy --all -c env=dev` (or push to trigger the infrastructure pipeline)
3. Push the new microservice's source code to its CodeCommit repo

No CDK code changes required — the app loops over the config array dynamically.

---

## Configuration Reference

Environment configs live in `config/{env}.json`. See `examples/full-config-reference.json` for all available options.

### Placeholder Tokens

| Token | Resolves To | CloudFormation |
|---|---|---|
| `{env}` | Environment name (dev, staging, prod) | N/A (resolved at synth) |
| `{account_no}` | AWS Account ID | `AWS::AccountId` |
| `{account_region}` | AWS Region | `AWS::Region` |
| `{account_partition}` | AWS Partition | `AWS::Partition` |

---

## Useful Commands

| Command | Description |
|---|---|
| `cdk ls -c env=dev` | List all stacks |
| `cdk synth -c env=dev` | Synthesize CloudFormation templates |
| `cdk diff --all -c env=dev` | Show pending changes vs deployed |
| `cdk deploy --all -c env=dev` | Deploy all stacks |
| `cdk destroy --all -c env=dev` | Tear down all stacks |
| `pytest` | Run unit tests |

---

## Security

- All S3 buckets enforce SSL (TLS 1.2+) and block public access
- KMS encryption enabled for S3, CloudWatch Logs, and CloudFront
- IAM roles follow least-privilege (scoped to specific bucket ARNs, log groups, distributions)
- ASH (Automated Security Helper) runs in the test phase to scan for security issues in IaC templates
- CloudFront uses Origin Access Control (OAC) with sigv4 signing (no legacy OAI)
