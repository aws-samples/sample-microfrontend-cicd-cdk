# Micro-Frontend Architecture with Webpack Module Federation and AWS CI/CD

A reference implementation for the AWS Prescriptive Guidance (APG) pattern: **Independently Deployable Frontend Microservices on AWS using Webpack Module Federation, CodePipeline, and CloudFront**.

This repository contains three independently deployable frontend applications and the AWS CDK infrastructure that provisions their CI/CD pipelines.


## Authors and acknowledgment
We would like to thank the following contributors for their valuable input and work on this project _(sorted alphabetically)_:

- Aditya Ambati
- Anand Krishna Varanasi
- Dadi T.V.R.L.Phani Kumar 
- Jagdish Komakula
- Rohit Saha
- Sanjeeva Kaki

## Architecture Overview

![Architecture Diagram](Architecture.png)

The diagram above illustrates the end-to-end architecture:

- **Source Layer** — Each micro-frontend (Shell, Tasks, Analytics) and the Infrastructure CDK code live in separate AWS CodeCommit repositories, enabling independent development and release cycles.
- **CI/CD Layer** — AWS CodePipeline orchestrates the workflow per microservice: Source → Build (CodeBuild) → Test (CodeBuild with ASH security scanning) → Manual Approval → Deploy (S3 + CloudFront invalidation).
- **Hosting Layer** — All built assets are deployed to a single Amazon S3 bucket under path-based prefixes (`/`, `/tasks/`, `/analytics/`). Amazon CloudFront serves the content globally with low latency and HTTPS.
- **Runtime Integration** — The Shell application loads remote modules (`remoteEntry.js`) from `/tasks/` and `/analytics/` paths at runtime using Webpack Module Federation. No rebuild of the shell is needed when a remote is updated.

### Key Infrastructure Components

| Component | Purpose |
|-----------|---------|
| Amazon CloudFront | Global CDN with single distribution serving all micro-frontends |
| Amazon S3 | Static asset hosting with path-based separation per app |
| AWS CodePipeline | CI/CD orchestration with source, build, test, approval, and deploy stages |
| AWS CodeBuild | Build and test execution with ASH security scanning |
| AWS KMS | Encryption for S3 buckets and CloudWatch log groups |
| AWS CDK | Infrastructure as Code for provisioning all resources |

## Repository Structure

```
sample-microfrontend-cicd-cdk/
├── apps/
│   ├── shell/              # Host application (navigation, shared state)
│   ├── tasks/              # Tasks micro-frontend (Kanban board)
│   └── analytics/          # Analytics micro-frontend (dashboards)
├── web-pack-cdk/           # AWS CDK infrastructure (Python)
│   ├── config/dev.json     # Environment configuration
│   ├── web_pack_cdk/       # CDK constructs and stacks
│   └── tests/              # Infrastructure unit tests
├── package.json            # Root workspace configuration
└── README.md
```

## Advantages of This Architecture

### Independent Deployability
Each micro-frontend has its own CI/CD pipeline. Teams can deploy updates to the Tasks board without touching the Analytics dashboard or the Shell. This reduces deployment risk and enables faster release cycles.

### Technology Isolation
Module Federation allows each remote to be built independently. A bug in one micro-frontend does not block deployment of others. Each team owns their build, test, and release process end-to-end.

### Shared Dependencies Without Duplication
React and ReactDOM are declared as shared singletons. The browser loads them once regardless of how many micro-frontends are active, keeping bundle sizes small and avoiding version conflicts.

### Runtime Integration
The shell loads remote modules at runtime via `remoteEntry.js` manifests. No rebuild of the shell is required when a remote is updated — the next page load picks up the latest version automatically (subject to CloudFront cache TTL).

### Scalable Team Structure
New micro-frontends need a new app folder (`apps/<name>`) with the frontend source code. For this sample repo, all apps are kept under `apps/` for convenience, but per true micro-frontend architecture each app can live in its own separate repository — the CDK config already provisions a dedicated CodeCommit repo per microservice, so splitting them out is a natural fit. On the infrastructure side, updating the config file alone is sufficient — just add a new entry to the `microservices` array in `web-pack-cdk/config/<env>.json`; no CDK code changes are needed. `app.py` iterates over that array and provisions a full stack (CodeCommit repo, CodeBuild projects, CodePipeline, S3 deploy, CloudFront invalidation) per entry automatically. See `web-pack-cdk/examples/full-config-reference.json` for all supported fields.

### Global Low-Latency Delivery
All assets are served through Amazon CloudFront with S3 as the origin. Users worldwide get fast load times with edge caching and automatic HTTPS.

## Prerequisites

- **Node.js 24+** and **npm 11+**
- **Python 3.14+** (for CDK infrastructure)
- **AWS CDK CLI** (`npm install -g aws-cdk`)
- **AWS CLI** configured with appropriate credentials
- Free TCP ports `3000`, `3001`, `3002` for local development

## Local Development

### Install dependencies

```bash
npm install
```

This installs dependencies for all three apps via npm workspaces.

### Run all apps locally

```bash
npm start
```

| URL | App |
|-----|-----|
| http://localhost:3000/ | Shell (host) |
| http://localhost:3001/tasks/ | Tasks remote |
| http://localhost:3002/analytics/ | Analytics remote |

Open http://localhost:3000 to see the full application with all remotes loaded.

### Run a single app

```bash
npm run start:shell
npm run start:tasks
npm run start:analytics
```

### Build for production

```bash
npm run build
```

Each app outputs static assets to `apps/<name>/dist/`.

## Deployment Procedure

### Step 1: Bootstrap CDK (one-time)

```bash
cd web-pack-cdk
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cdk bootstrap
```

### Step 2: Deploy shared infrastructure

The shared stack creates the S3 bucket, CloudFront distribution, and KMS key:

```bash
cdk deploy dev-shared-infra -c env=dev
```

### Step 3: Deploy microservice pipelines

Each microservice gets its own stack with CodeCommit repo, CodeBuild projects, and CodePipeline:

```bash
cdk deploy dev-frontend-microservice-shell -c env=dev
cdk deploy dev-frontend-microservice-tasks -c env=dev
cdk deploy dev-frontend-microservice-analytics -c env=dev
```

Or deploy all at once:

```bash
cdk deploy --all -c env=dev
```

### Step 4: Push code to trigger pipelines

Once the infrastructure is deployed, push code to the CodeCommit repositories to trigger the pipelines:

```bash
# For each repo (shell-repo, tasks-repo, analytics-repo):
git remote add codecommit <codecommit-repo-url>
git push codecommit dev
```

### Pipeline Stages

Each microservice pipeline executes the following stages:

| Stage | Action | Buildspec | Description |
|-------|--------|-----------|-------------|
| Source | CodeCommit | — | Triggers on push to the configured branch |
| BuildAndTest | CodeBuild (Build) | `build-buildspec.yaml` | `npm install` → `npm run build` → outputs artifact (runs in parallel with Test) |
| BuildAndTest | CodeBuild (Test) | `test-buildspec.yaml` | Runs Automated Security Helper (ASH) scan (runs in parallel with Build) |
| Approval | Manual | — | Human review gate before production deploy |
| Deploy | S3 Deploy | — | Extracts build artifact to S3 bucket |
| PostDeploy | CodeBuild | `deploy-buildspec.yaml` | Invalidates CloudFront cache |

### S3 Folder Layout

After deployment, the S3 bucket contains:

```
s3://dev-web-assets-<account>-<region>/
├── index.html              ← Shell app (root)
├── main.js
├── *.js
├── tasks/
│   ├── remoteEntry.js      ← Tasks federation manifest
│   └── *.js
└── analytics/
    ├── remoteEntry.js      ← Analytics federation manifest
    └── *.js
```

### Environment Variables

The deploy CodeBuild projects use these environment variables:

| Variable | Description | Set By |
|----------|-------------|--------|
| `DISTRIBUTION_ID` | CloudFront distribution ID for cache invalidation | CDK (resolved from shared stack) |
| `ENVIRONMENT` | Environment name (dev, staging, prod) | CDK config |

The target S3 bucket is not passed as an environment variable — artifacts are uploaded by the pipeline's S3 Deploy action, configured via `s3_bucket_ref` in `config/<env>.json`.

### Adding a New Environment

1. Create a new config file: `web-pack-cdk/config/prod.json`
2. Update values (branch, bucket names, distribution settings)
3. Deploy: `cdk deploy --all -c env=prod`

## Infrastructure Tests

```bash
cd web-pack-cdk
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Troubleshooting

**Shell shows "Loading tasks module…" forever**
The Tasks remote dev server isn't running. Start it with `npm run start:tasks` and verify http://localhost:3001/tasks/remoteEntry.js returns 200.

**Chunk load errors in browser console**
Verify that `output.publicPath` is set to `'auto'` in each remote's `webpack.config.js`. This ensures chunks load from the remote's origin, not the shell's.

**CloudFront serving stale content after deploy**
The deploy buildspec invalidates the cache automatically. If you still see stale content, check that `DISTRIBUTION_ID` is set correctly in the deploy CodeBuild project environment variables.

**CDK deploy fails with "bucket already exists"**
S3 bucket names are globally unique. Update the bucket name pattern in `config/dev.json` to include your account number and region (already configured by default).

**Pipeline not triggering on push**
Verify you're pushing to the correct branch configured in `config/dev.json` (default: `dev`). The EventBridge rule only triggers on the configured branch.


## Production Recommendations

### Use a Custom ACM Certificate for TLS Enforcement

The CDK code sets `minimum_protocol_version=TLS_V1_2_2021` on the CloudFront distribution. However, this setting only takes effect when a **custom ACM certificate** is attached. When using the default CloudFront domain (`*.cloudfront.net`), CloudFront forces a minimum of TLSv1 regardless of this configuration.

For production deployments, attach a custom domain with an AWS Certificate Manager (ACM) certificate to enforce TLS 1.2 as the minimum protocol version:

1. **Request or import a certificate** in ACM (must be in `us-east-1` for CloudFront):
   ```bash
   aws acm request-certificate \
     --domain-name app.example.com \
     --validation-method DNS \
     --region us-east-1
   ```

2. **Validate the certificate** by adding the DNS CNAME records that ACM provides.

3. **Update your CDK configuration** (`config/dev.json` or equivalent) to supply the certificate ARN and custom domain:
   ```json
   {
     "cloudfront": {
       "certificate_arn": "arn:aws:acm:us-east-1:account_no:certificate/abc-123",
       "domain_names": ["app.example.com"],
       "minimum_protocol_version": "TLSv1.2_2021"
     }
   }
   ```

4. **Create a DNS alias** (Route 53 or your DNS provider) pointing `app.example.com` to the CloudFront distribution domain name.

Without a custom certificate, clients may negotiate connections using older TLS versions (TLSv1.0/1.1), which have known vulnerabilities. Attaching an ACM certificate ensures that the `TLS_V1_2_2021` security policy is enforced at the edge, rejecting connections that do not support TLS 1.2 or later.

---

# Disclaimer

This application is a **reference implementation** for the AWS Prescriptive Guidance (APG) pattern. It demonstrates micro-frontend architecture with Webpack Module Federation and AWS CI/CD pipelines. Please treat it as a starting point for learning and experimentation rather than a production-ready solution.

Static assets are deployed to Amazon S3 and served via Amazon CloudFront. CI/CD pipelines use AWS CodePipeline, CodeBuild, and CodeCommit. It is the deployer's responsibility to review and adapt security configurations (IAM policies, bucket policies, CloudFront settings, KMS encryption) to meet their organization's requirements before any production use.

# Security

This repository is a sample application provided for educational purposes and may be updated without considering backward compatibility. You must determine how the [AWS Shared Responsibility Model](https://aws.amazon.com/compliance/shared-responsibility-model/) applies to your specific use case and implement the necessary controls to achieve your desired security outcomes.

Ultimately it is your responsibility to ensure all aspects of your deployment are secure. We provide security best practices in the repository documentation and a secure baseline, but Amazon holds no responsibility for the security of applications built from this sample.