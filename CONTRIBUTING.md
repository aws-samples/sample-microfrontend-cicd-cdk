# Contributing Guidelines

Thank you for your interest in contributing to this project. Whether it's a bug report, new feature, or documentation improvement, we value contributions from the community.

## Reporting Bugs and Requesting Features

Use the [GitHub issue tracker](https://github.com/aws-samples/sample-microservice-frontend-cicd-cdk/issues) to report bugs or suggest features. Before filing, check existing open and recently closed issues to avoid duplicates.

For bug reports, include:

- Steps to reproduce
- Expected vs actual behavior
- Node.js and npm versions
- Browser and OS details

## Contributing Code

### 1. Open an Issue First

Describe what you intend to contribute. This avoids duplicate work and gives maintainers a chance to provide early feedback on approach.

### 2. Set Up Your Environment

Prerequisites:

- **Node.js 20+** and **npm 9+**
- **Python 3.11+** (for CDK infrastructure)
- **AWS CDK CLI** (`npm install -g aws-cdk`)
- Free TCP ports `3000`, `3001`, `3002` for local development

```bash
git clone https://github.com/aws-samples/sample-microservice-frontend-cicd-cdk.git
cd microservice-frontend-cicd-cdk
npm install
npm start
```

### 3. Implement Your Change

Guidelines:

- One logical change per pull request. Related changes (e.g. a feature + its documentation) are fine together; unrelated changes should be separate PRs.
- Follow the code style around you. Match existing patterns for Webpack configs, CDK constructs, and React components.
- If adding a new micro-frontend app, follow the structure of existing apps (`apps/shell`, `apps/tasks`, `apps/analytics`).
- If modifying CDK infrastructure, run the infrastructure tests before submitting:
  ```bash
  cd web-pack-cdk
  source .venv/bin/activate
  pytest tests/ -v
  ```
- Verify your frontend changes build cleanly:
  ```bash
  npm run build
  ```

### 4. Commit Messages

Commit messages should follow [Conventional Commits](https://www.conventionalcommits.org):

```
feat(tasks): add drag-and-drop reordering to kanban board

Enables users to reorder tasks within a column using HTML5 drag-and-drop
API with keyboard accessibility support.

Closes #42
```

Rules:
- Title format: `type(scope): description` — lowercase, no period at the end.
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `ci`
- Use imperative mood ("add" not "added" or "adds").
- Body: explain motivation (why, not what). Reference issues with `Closes #xxx`.

### 5. Pull Request

- Fork the repo and open a PR against `main`.
- Keep the PR title and description accurate — they become the squash commit message.
- Iterate on review feedback by pushing new commits to the same branch.

#### PR Checklist

- [ ] Changes build without errors (`npm run build`)
- [ ] CDK infrastructure tests pass (if applicable)
- [ ] Documentation updated (README or inline comments as appropriate)
- [ ] Title follows conventional commits format
- [ ] No secrets or credentials committed

## Repository Structure

```
microservice-frontend-cicd-cdk/
├── apps/
│   ├── shell/              # Host application (navigation, shared state)
│   ├── tasks/              # Tasks micro-frontend (Kanban board)
│   └── analytics/          # Analytics micro-frontend (dashboards)
├── web-pack-cdk/           # AWS CDK infrastructure (Python)
│   ├── config/dev.json     # Environment configuration
│   ├── web_pack_cdk/       # CDK constructs and stacks
│   └── tests/              # Infrastructure unit tests
└── package.json            # Root workspace configuration
```

When making changes, be mindful of which layer you're working in:

- **Frontend apps** (`apps/`) — TypeScript, React, Webpack Module Federation
- **Infrastructure** (`web-pack-cdk/`) — Python, AWS CDK

## Code of Conduct

This project has adopted the [Amazon Open Source Code of Conduct](https://aws.github.io/code-of-conduct). For questions, contact opensource-codeofconduct@amazon.com.

## Security Issue Notifications

If you discover a potential security issue, notify AWS/Amazon Security via the [vulnerability reporting page](http://aws.amazon.com/security/vulnerability-reporting/). Do **not** create a public GitHub issue.

## Licensing

See the [LICENSE](LICENSE) file for distribution terms. We may ask you to confirm the licensing of your contribution.

---
&copy; Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
