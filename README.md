# Specter099 Shared GitHub Actions

Reusable workflows and composite actions for CDK projects.

## Quick Reference

| Name | Type | Use When |
|------|------|----------|
| `cdk-review` | Workflow | PR check for a CDK-only project |
| `cdk-deploy` | Workflow | Deploy CDK-only project to prod |
| `static-site-review` | Workflow | PR check for frontend + CDK project |
| `static-site-deploy` | Workflow | Deploy frontend + CDK project to prod |
| `repo-backup` | Workflow | Back up repo zip to S3 |
| `python-ci` | Workflow | PR check for any pure Python project |
| `validate-bucket-names` | Workflow | Enforce S3 bucket naming convention on PRs |
| `access-analyzer-check` | Workflow | IAM Access Analyzer public-access check |
| `gitleaks` | Workflow | Standalone secret scan |
| `setup-cdk` | Action | Composite action — install Python/Node/CDK |
| `access-analyzer` | Action | Composite — scan CFN templates for public access |
| `ship-logs` | Action | Composite — upload step logs to S3/CloudWatch |

> **AWS role:** Every AWS workflow reads `AWS_ROLE_ARN` from a secret or, failing that, a variable, on the calling repo or its `production` environment (or the environment passed via the `environment` input). A secret wins when both exist. If neither is set, the job fails with a clear error. The one exception is `cdk-review` with `require-aws: false`.

---

## Saving CI minutes

`cdk-review`, `static-site-review` and `python-ci` run on Dependabot's dependency bumps (pip, npm and so on) and skip only its GitHub Actions bumps (`dependabot/github_actions/` branches), which change SHA pins and no application code. Those run in a separate `dependabot` job with a read-only token and no AWS access, so synth, diff, CDK Nag and Access Analyzer do not run: check those before merging a CDK bump. If a repo requires the normal check, also require the `Dependabot: …` one, because the normal check counts as passing when skipped. `gitleaks`, `validate-bucket-names` and `access-analyzer-check` skip every Dependabot PR.

A skipped required status check is treated as passing, so a skipped PR looks the same as a tested one. Deploy and backup workflows are not skipped — those run after merge.

Reusable `workflow_call` targets cannot filter paths. Add this to every caller PR workflow so docs-only PRs don't pay for synth, npm, or Access Analyzer:

```yaml
on:
  pull_request:
    branches: [main]
    paths-ignore:
      - "**/*.md"
      - "docs/**"
      - "LICENSE"
```

`scripts/check_workflow_invariants.py` enforces both conventions when run against a caller (`WF015` a Dependabot condition on each check job, `WF016` paths-ignore). `self-test.yml` in this repo already has both.

Static-site repos that bundle arm64 Docker/Lambda assets must pass `enable-docker-bundling: true` to `static-site-deploy`; the default is `false` so pure S3/CloudFront sites skip QEMU/Buildx setup.

---

## CDK Workflows

### `cdk-review`

Lints, unit tests, and dependency-audits a CDK Python project, then runs `cdk synth` + `cdk diff` and posts the diff as a PR comment (updates in place on re-run).

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `aws-region` | no | `us-east-1` | AWS region |
| `cdk-version` | no | `2.1149.0` | CDK CLI version |
| `require-aws` | no | `true` | Fail when no `AWS_ROLE_ARN` is available. Set `false` only for repos with no AWS access; synth/diff/Nag/Access Analyzer are then skipped |
| `smoke-test-url` | no | `""` | Unused — accepted for interface parity with deploy |

**Usage**

```yaml
jobs:
  review:
    uses: Specter099/.github/.github/workflows/cdk-review.yml@main
    secrets: inherit
    with:
      aws-region: us-east-1          # optional
      cdk-version: "2.1149.0"        # optional
```

---

### `cdk-deploy`

Deploys a CDK Python project to the `production` environment with `--require-approval never`. Uploads `outputs.json` as an artifact and writes stack outputs to the job summary. Optionally curls a URL for a smoke test.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `aws-region` | no | `us-east-1` | AWS region |
| `cdk-version` | no | `2.1149.0` | CDK CLI version |
| `smoke-test-url` | no | `""` | URL to curl after deploy |

**Usage**

```yaml
jobs:
  deploy:
    uses: Specter099/.github/.github/workflows/cdk-deploy.yml@main
    secrets: inherit
    with:
      smoke-test-url: https://example.com   # optional
```

---

## Static Site Workflows

### `static-site-review`

PR check for a monorepo with a frontend (npm) and a CDK infra directory. Lints and tests both, builds the frontend, then synths and diffs CDK and posts the diff as a PR comment.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `frontend-dir` | **yes** | — | Path to dir containing `package.json` |
| `infra-dir` | **yes** | — | Path to dir containing `app.py` |
| `aws-region` | no | `us-east-1` | AWS region |
| `cdk-version` | no | `2.1149.0` | CDK CLI version |
| `skip-frontend-tests` | no | `false` | Skip `npm run test` (for repos without tests) |

**Usage**

```yaml
jobs:
  review:
    uses: Specter099/.github/.github/workflows/static-site-review.yml@main
    secrets: inherit
    with:
      frontend-dir: frontend
      infra-dir: infra
      skip-frontend-tests: false     # optional
```

---

### `static-site-deploy`

Builds the frontend with `npm run build`, then deploys CDK to the `production` environment. Uploads stack outputs as an artifact and optionally runs a smoke test.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `frontend-dir` | **yes** | — | Path to dir containing `package.json` |
| `infra-dir` | **yes** | — | Path to dir containing `app.py` |
| `aws-region` | no | `us-east-1` | AWS region |
| `cdk-version` | no | `2.1149.0` | CDK CLI version |
| `smoke-test-url` | no | `""` | URL to curl after deploy |

**Usage**

```yaml
jobs:
  deploy:
    uses: Specter099/.github/.github/workflows/static-site-deploy.yml@main
    secrets: inherit
    with:
      frontend-dir: frontend
      infra-dir: infra
      smoke-test-url: https://example.com   # optional
```

---

## Utilities

### `repo-backup`

Archives the repo at HEAD with `git archive`, uploads a timestamped zip (`<repo>-YYYY-MM-DD-<sha7>.zip`) to S3, and writes backup details to the job summary. Supports `workflow_call` and `workflow_dispatch`.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `s3-bucket` | **yes** | — | S3 bucket name |
| `s3-prefix` | no | repo name | Key prefix (folder) within the bucket |
| `aws-region` | no | `us-east-1` | AWS region of the bucket |
| `environment` | no | `backup` | GitHub environment with `AWS_ROLE_ARN` secret |

**Usage**

```yaml
jobs:
  backup:
    uses: Specter099/.github/.github/workflows/repo-backup.yml@main
    secrets: inherit
    with:
      s3-bucket: my-backups-bucket
      s3-prefix: my-repo              # optional, defaults to repo name
```

---

## Python CI

### `python-ci`

Lints, format-checks, and secret-scans a pure Python project, then runs pytest. No AWS credentials required.

> **Requires:** `ruff` and `pytest` must be present in the caller's requirements file.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `python-versions` | no | `'["3.12"]'` | JSON array of Python versions for the matrix |
| `requirements-path` | no | `"requirements-dev.txt"` | Path to dev requirements file |
| `tests-dir` | no | `"tests/"` | Directory passed to pytest |
| `lint-paths` | no | `"."` | Space-separated paths for `ruff check` and `ruff format --check` (e.g. `"src tests"`) |
| `mypy-command` | no | `""` | Single mypy command (e.g. `"mypy src"`), run after lint. Empty skips it. Caller's dev dependencies must provide mypy |
| `pip-audit-args` | no | `""` | Extra pip-audit arguments (e.g. `"--ignore-vuln CVE-2026-3219"`); used when `pip-audit` is true |
| `coverage-source` | no | `""` | Package measured by pytest-cov (`--cov=<value>`); empty means plain `--cov` |

**Usage**

```yaml
jobs:
  ci:
    uses: Specter099/.github/.github/workflows/python-ci.yml@main
    with:
      python-versions: '["3.12"]'            # optional
      requirements-path: requirements-dev.txt  # optional
      tests-dir: tests/                        # optional
```

> **Note:** gitleaks scans the full git history once per run (on the first matrix version). `GITHUB_TOKEN` is injected automatically. Organization-owned repos beyond gitleaks' free tier can pass an optional `GITLEAKS_LICENSE` secret (also accepted by `gitleaks.yml`).

---

### `python-build.yml`

Tests a Python package and builds its sdist and wheel, uploading them as the `dist` artifact. It does **not** publish: PyPI Trusted Publishing checks the `job_workflow_ref` claim, which inside a reusable workflow names this file instead of the caller's, so the `publish` job must stay in the caller's own workflow (the file registered as the Trusted Publisher on PyPI).

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `python-versions` | no | `'["3.11","3.12"]'` | JSON array for the test matrix |
| `build-python-version` | no | `"3.12"` | Python used to build |
| `install-command` | no | `pip install -e .[dev]` | Single install command |
| `test-command` | no | `pytest` | Single test command |

```yaml
on:
  release:
    types: [published]
jobs:
  build:
    uses: Specter099/.github/.github/workflows/python-build.yml@main
    permissions:
      contents: read
```

Then add a `publish` job in the same caller file (`needs: build`, `environment: pypi`, `permissions: id-token: write`) that downloads the `dist` artifact and runs `pypa/gh-action-pypi-publish`. A complete example is in the header comment of `python-build.yml`.

### `stale.yml`

Marks and closes inactive issues and PRs. Call it from a `schedule` trigger; the caller must grant `issues: write` and `pull-requests: write`.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `days-before-issue-stale` | no | `60` | Days before an issue is marked stale |
| `days-before-pr-stale` | no | `30` | Days before a PR is marked stale |
| `days-before-close` | no | `14` | Days after the stale label before closing |
| `exempt-labels` | no | `"pinned,security"` | Labels that exempt issues and PRs |

```yaml
jobs:
  stale:
    uses: Specter099/.github/.github/workflows/stale.yml@main
    permissions:
      issues: write
      pull-requests: write
```

### `verify-oidc.yml`

Inert check that the caller assumes its own per-repo AWS role: it runs `sts:GetCallerIdentity` and prints the `assumedRoleId` to the job summary. Compare that value with `aws iam get-role`; a green check alone proves nothing.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `expected-role-name` | yes | | Role name to compare against in the summary |
| `aws-region` | no | `us-east-1` | AWS region |
| `environment` | no | `production` | GitHub environment, so the token subject matches a deploy |

```yaml
on:
  workflow_dispatch:
jobs:
  verify:
    uses: Specter099/.github/.github/workflows/verify-oidc.yml@main
    permissions:
      id-token: write
      contents: read
    with:
      expected-role-name: github-actions-my-repo
```

> **Access Analyzer:** the per-repo `security.yml` copies that run CDK synth plus Access Analyzer are covered by `access-analyzer-check.yml` and `cdk-review.yml`; migrate callers to those instead of adding another workflow.

---

## Local development

Run the gate before committing. It executes the same stages as
`.github/workflows/self-test.yml`, so a green run locally means a green check on
the PR — and it takes about three seconds.

```bash
pip install -r requirements-dev.txt
./scripts/local-ci.sh
```

| Flag | What it does |
|------|--------------|
| *(none)* | yamllint, ruff, pytest, workflow invariants, actionlint; zizmor advisory |
| `--fix` | `ruff format` first, then the gate |
| `--strict` | Ignore the invariants baseline — shows the outstanding work list |
| `--fast` | Explicitly opt out of `zizmor` and `actionlint` (skipped, not missing) |
| `--cdk-project DIR` | Also run the CD-side checks against a caller repo (below) |
| `--act` | Execute `self-test.yml` locally under [`act`](https://github.com/nektos/act) (needs Docker) |
| `--install-hook` | Install as `.git/hooks/pre-commit` (bypass with `git commit --no-verify`) |

Stages come in three kinds, and the distinction is load-bearing:

- **required** — `yamllint`, `ruff`, `pytest`, workflow invariants, `actionlint`.
  These are what CI runs. If one *cannot* run because its tool is absent, the
  verdict is **INCOMPLETE** (exit 1), never PASS. An earlier version skipped a
  missing `yamllint` and still printed "Safe to commit", which reproduced the
  very local/CI divergence the gate exists to prevent — "I didn't check" is not
  "it's fine".
- **advisory** — `zizmor`, `act`. Report findings, never block.
- **optional** — `cdk`, `aws`. Only used by the CD stages; skipped when absent.

`actionlint` is auto-installed via `go install` at a pinned version when Go is
present; if one is already on `PATH` at a different version, the gate says so,
since two versions report different findings. Use `--fast` to opt out of
`zizmor` and `actionlint` explicitly — an explicit opt-out counts as skipped
rather than missing, so PASS is still reachable.

Python tools are invoked as `python3 -m ruff` / `python3 -m pytest` rather than
via a bare command, and `ruff` is pinned exactly in `requirements-dev.txt`.
Both are load-bearing: a `ruff` shadowed earlier on `PATH` was a different
version with a different default rule set than the one `pip` installed, which is
the "green locally, red in CI" divergence this gate exists to prevent.
`ruff.toml` then declares the rule set explicitly so a version bump can't move
the goalposts silently.

### Testing the CD path

A deploy can't be genuinely rehearsed locally — it needs AWS and a real CDK app.
What `--cdk-project` does instead is run the checks `cdk-review` would run,
against a real synthesized template tree:

```bash
./scripts/local-ci.sh --cdk-project ../bitwarden-cdk
```

That runs `cdk synth`, then validates bucket names against both the Python
source and the synthesized templates, then runs the IAM Access Analyzer check —
which needs real credentials and is skipped with a notice if `aws sts
get-caller-identity` fails. It also runs the workflow invariants against the
caller repo, which is where trigger-convention violations tend to live.

### Workflow invariants

`scripts/check_workflow_invariants.py` enforces the conventions in this document
that no off-the-shelf linter knows about — undeclared `workflow_call` secrets,
unpinned internal actions, `pull_request_target`, script injection into `run:`,
checks leaking into deploy workflows, README examples passing inputs that don't
exist, Dependabot skips on check jobs, and `paths-ignore` on PR triggers.
`--list-checks` prints all of them.

Findings that predate the checker are accepted in
`.github/workflow-invariants-baseline.yml`. That file is a **work list, not a
suppression list**: each entry cites the review finding it corresponds to, and
deleting an entry is how you claim the fix. A test asserts the baseline contains
no stale entries, so fixing something forces its entry out and a later
regression has nothing left to hide behind.

**New violations fail the gate at every severity, baselined ones don't.** The
gate always passes `--fail-on-warn`, so a newly-introduced `warn` finding blocks
just as an `error` does — the severities rank importance, they don't decide what
blocks. This matters because WF004 (mutable internal `@main`) and WF007
(forgeable `GITHUB_OUTPUT` delimiter) are `warn`, and those are two of the
security findings the review pins down; leaving them advisory in the mode CI
runs would have let a fresh violation of either through the required check.
Running the checker directly without `--fail-on-warn` is the lenient mode.

---

## Composite Actions

### `setup-cdk`

Installs Python 3.12, Node 22, a pinned CDK CLI version globally, and Python dependencies from a requirements file. Used internally by all workflows above; can also be referenced directly.

**Inputs**

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `cdk-version` | no | `2.1149.0` | CDK CLI npm version |
| `requirements-path` | no | `requirements.txt` | Path to `requirements.txt` relative to repo root |

**Usage**

```yaml
- uses: Specter099/.github/.github/actions/setup-cdk@main
  with:
    cdk-version: "2.1149.0"
    requirements-path: infra/requirements.txt
```

---

## Helper Scripts

CLI scripts under `scripts/`, used by the workflows above and runnable
locally. Both exit `0` on success, `1` on violations, and `2` when the scan
could not be completed (parse or API errors). Tests live in `tests/`
(`pytest tests/ -v`).

### `scripts/validate_bucket_names.py`

Checks S3 bucket names against the `{prefix}-{12-digit-account-id}-{aws-region}-an`
convention. Scans Python source via AST for `bucket_name=` kwargs (string
literals fully validated; f-strings validated best-effort on their literal
parts) and/or synthesized CloudFormation templates for `BucketName`
properties.

```bash
python scripts/validate_bucket_names.py --path /path/to/cdk/project
python scripts/validate_bucket_names.py --template-dir /path/to/cdk.out
```

### `scripts/check_no_public_access.py`

Extracts resource policies from synthesized CloudFormation templates and
calls the IAM Access Analyzer `CheckNoPublicAccess` API for each.
Supported types include S3 bucket/access-point policies, SQS, SNS, KMS,
ECR, Secrets Manager, EFS, OpenSearch, API Gateway REST APIs, Backup
vaults, Kinesis, and DynamoDB resource policies. Requires AWS credentials.

```bash
python scripts/check_no_public_access.py --template-dir /path/to/cdk.out
```

---

## Default PR Template

[`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md) in this repo is picked up by GitHub as the **org-wide default pull request template**. Any repo in the `Specter099` org that doesn't define its own `.github/pull_request_template.md` will use it automatically — no per-repo setup required.
