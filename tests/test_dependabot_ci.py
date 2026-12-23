"""Dependabot's dependency bumps must be tested, and never with AWS access."""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
CODE_CHECKS = {
    "python-ci.yml": "ci",
    "cdk-review.yml": "review",
    "static-site-review.yml": "review",
}
AWS_MARKERS = (
    "aws-actions/configure-aws-credentials",
    "actions/access-analyzer",
    "actions/ship-logs",
    "cdk synth",
    "cdk diff",
)


def load_job(filename):
    doc = yaml.safe_load((WORKFLOWS / filename).read_text())
    return doc["jobs"][CODE_CHECKS[filename]]


@pytest.mark.parametrize("filename", CODE_CHECKS)
def test_only_github_actions_bumps_are_skipped(filename):
    assert load_job(filename)["if"] == (
        "${{ github.actor != 'dependabot[bot]' || "
        "!startsWith(github.head_ref || github.ref_name, "
        "'dependabot/github_actions/') }}"
    )


@pytest.mark.parametrize("filename", CODE_CHECKS)
def test_dependabot_never_gets_the_aws_role(filename):
    job = load_job(filename)
    assert job["env"]["AWS_ROLE_ARN"] == (
        "${{ github.actor != 'dependabot[bot]' && "
        "(secrets.AWS_ROLE_ARN || vars.AWS_ROLE_ARN) || '' }}"
    )
    # Nothing may bypass the guarded value by reading the source directly.
    assert "AWS_ROLE_ARN" not in str(
        [s.get("with", {}).get("role-to-assume", "") for s in job["steps"]]
    ).replace("env.AWS_ROLE_ARN", "")


@pytest.mark.parametrize("filename", CODE_CHECKS)
def test_steps_that_need_aws_are_skipped_without_a_role(filename):
    hits = 0
    for step in load_job(filename)["steps"]:
        text = f"{step.get('uses', '')} {step.get('run', '')}"
        if any(marker in text for marker in AWS_MARKERS):
            hits += 1
            cond = str(step.get("if", ""))
            assert (
                "env.AWS_ROLE_ARN != ''" in cond
                or "steps.configure-aws-credentials.outcome == 'success'" in cond
            ), step["name"]
    assert hits
