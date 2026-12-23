# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Shared GitHub Actions reusable workflows and composite actions for the Specter099 user account (not an org — no org-level secrets/variables exist). Provides standardized CI/CD pipelines for CDK projects, static sites (frontend + CDK infra), pure Python libraries, repo backups to S3, secret scanning, IAM Access Analyzer checks, and S3 bucket naming convention enforcement. Consumed by caller repos via `uses: Specter099/.github/.github/workflows/<name>@main`.

## Common Commands

# The pre-commit gate — run this before every commit. Mirrors self-test.yml,
# so green here means green in CI. ~3s.
./scripts/local-ci.sh

# ...auto-formatting first, and showing the baselined work list
./scripts/local-ci.sh --fix
./scripts/local-ci.sh --strict

# Install it as a git pre-commit hook (bypass with git commit --no-verify)
./scripts/local-ci.sh --install-hook

# CD-side checks against a caller repo: synth, then bucket names + access analyzer
./scripts/local-ci.sh --cdk-project ../bitwarden-cdk

# Lint all YAML files
yamllint -c .yamllint.yml .github/

# Org workflow conventions (also runnable against a caller repo)
python scripts/check_workflow_invariants.py --list-checks
python scripts/check_workflow_invariants.py --path ../bitwarden-cdk --strict

# Validate bucket naming script locally
python scripts/validate_bucket_names.py --path /path/to/cdk/project

# Run access analyzer check locally (requires AWS credentials)
python scripts/check_no_public_access.py --template-dir /path/to/cdk.out

# Run this repo's own tests (same as self-test.yml CI)
pytest tests/ -v

## Directory Structure

.github/
  workflows/
    cdk-review.yml            # PR check: lint, test, SAST, synth, diff, CDK Nag, Access Analyzer
    cdk-deploy.yml            # Deploy CDK stacks to production
    static-site-review.yml    # PR check: frontend + CDK infra
    static-site-deploy.yml    # Build frontend + deploy CDK
    python-ci.yml             # Lint (ruff), format, gitleaks, pytest
    python-build.yml          # Test + build for PyPI (publish job stays in caller: Trusted Publisher)
    stale.yml                 # Mark and close inactive issues and PRs
    verify-oidc.yml           # Inert check: caller assumes its own AWS role
    repo-backup.yml           # Archive repo to S3 (reusable)
    backup.yml                # Weekly self-backup (schedule: Sunday 02:00 UTC)
    access-analyzer-check.yml # IAM Access Analyzer public access check
    validate-bucket-names.yml # S3 bucket naming convention enforcement
    gitleaks.yml              # Secret scan (reusable wrapper)
    self-test.yml             # PR check for this repo (yamllint + pytest)
  actions/
    setup-cdk/action.yml      # Composite: Python 3.12 + Node 22 + CDK CLI
    access-analyzer/action.yml # Composite: scan CFN templates for public access
    ship-logs/action.yml      # Composite: upload step logs to S3/CloudWatch
    log-metadata/action.yml   # Composite: write run metadata.json for ship-logs
  dependabot.yml              # Weekly bumps for SHA-pinned actions
  PULL_REQUEST_TEMPLATE.md    # Org-wide default PR template (applies to any repo without its own)
  SECURITY.md, CODE_OF_CONDUCT.md, CONTRIBUTING.md, ISSUE_TEMPLATE/  # Account-wide defaults (repo must be public)
  workflow-invariants-baseline.yml  # Accepted (pre-existing) invariant findings — a work list
scripts/
  local-ci.sh                 # The pre-commit gate. Same stages as self-test.yml
  check_workflow_invariants.py # Org workflow conventions (WF001–WF016)
  check_no_public_access.py   # CLI for IAM Access Analyzer CheckNoPublicAccess API
  validate_bucket_names.py    # AST-based S3 bucket_name= convention checker
tests/                        # pytest suite for the helper scripts
docs/
  reviews/                    # Point-in-time security/efficiency reviews

## Architecture

All workflows use `workflow_call` triggers — caller repos reference them with `uses:` and pass inputs. AWS authentication is OIDC-based: callers provide `AWS_ROLE_ARN` as a secret or a variable on the repo or its GitHub environment (default: `production`). Workflows read `secrets.AWS_ROLE_ARN || vars.AWS_ROLE_ARN`, so a secret wins, and fail with a clear error when neither is set (`cdk-review` only skips, and only when `require-aws: false`). Every assume-role sets `role-session-name: gha-<run_id>-<attempt>` for CloudTrail; review workflows also cap sessions at 900s.

**Workflow dependency chain:**
- `cdk-review` and `cdk-deploy` both use the `setup-cdk` composite action
- `static-site-review` and `static-site-deploy` extend CDK workflows with frontend (npm) build/test steps
- `cdk-review` includes SAST (bandit), CDK Nag (informational), and IAM Access Analyzer in addition to synth/diff
- `python-ci` is standalone (no AWS credentials needed) — runs ruff, gitleaks, and pytest

**Trigger convention in caller repos:**
- All checks (review, security, tests, bucket-name validation) MUST trigger on `pull_request: [main]` only.
- `push: [main]` is reserved for deploy workflows (and scheduled backups).
- A caller workflow must never trigger on both `pull_request` and `push: [main]` — that double-runs the same checks at merge. Merge protection covers main-branch correctness; PR checks are the gate.
- Add `paths-ignore: ['**/*.md', 'docs/**', 'LICENSE']` on every PR-triggered check so docs-only PRs skip CI. Reusable `workflow_call` targets cannot filter paths; this has to live on the caller.
- `cdk-review`, `static-site-review` and `python-ci` test Dependabot's dependency bumps in a separate `dependabot` job, and skip only its `dependabot/github_actions/` branches. Keep `id-token`, secrets and `environment` out of that job: blanking the role is not enough, because `id-token: write` lets any package mint a token. Never widen the skip: a skipped required check is treated as passing. The other check workflows skip all Dependabot PRs.

**PR diff commenting:** `cdk-review` and `static-site-review` post CDK diff output as a PR comment, updating in place on re-runs.

**Bucket naming convention:** `{prefix}-{12-digit-account-id}-{aws-region}-an`. The `validate-bucket-names` workflow checks both Python source (AST parsing for `bucket_name=` kwargs) and synthesized CloudFormation templates.

## Configuration

| Secret/Variable | Scope | Purpose |
|---|---|---|
| `AWS_ROLE_ARN` | Secret or variable (repo or environment) | IAM role ARN for OIDC federation (all AWS workflows) |
| `GITLEAKS_LICENSE` | Secret (optional) | gitleaks-action licence for org repos past the free tier (`gitleaks`, `python-ci`) |
| `BACKUP_S3_BUCKET` | Repository variable | S3 bucket for repo backups (`backup.yml`) |
| `CDK_CLI_VERSION` | Repository variable | CDK CLI version fallback when the `cdk-version` input is unset |
| `CI_LOGS_BUCKET` | Repository variable | S3 bucket fallback for CI log shipping (`ship-logs`) |
| `CI_LOGS_LOG_GROUP` | Repository variable | CloudWatch log group fallback for CI log shipping (`ship-logs`) |

## Code Style

- YAML: `.yamllint.yml` config — line-length disabled, document-start disabled, truthy allows `on`
- Python: `ruff.toml` — `ruff format` defaults, and `select = ["E4", "E7", "E9", "F"]` (ruff's stable default set). Beyond that, follow existing style: type hints, argparse CLI, boto3.
- `ruff` is pinned exactly in `requirements-dev.txt`. It changes its default rule set between minor releases, so an unpinned linter means local and CI enforce different rules — that exact drift turned a green local run red in CI. Bump the pin deliberately and review `ruff.toml` alongside it.
- Broadening the ruff selection (`I`, `UP`, `RUF`, `SIM` are all reasonable) means fixing the findings that surface, so do it as its own change.
