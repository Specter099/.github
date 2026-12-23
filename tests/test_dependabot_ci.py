"""Dependabot's dependency bumps must be tested, and never with AWS access.

The job conditions are evaluated, not compared as text, so these tests catch a
condition that reads well but lets a scenario through.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
MAIN_JOBS = {
    "python-ci.yml": "ci",
    "cdk-review.yml": "review",
    "static-site-review.yml": "review",
}
BOT = "dependabot[bot]"
PIP = "dependabot/pip/ruff-1.0"
ACTIONS = "dependabot/github_actions/checkout-8"

# event, actor (last pusher), PR author, branch -> which jobs must run
SCENARIOS = {
    "person": ("pull_request", "me", "me", "feature/x", {"main"}),
    "pip bump": ("pull_request", BOT, BOT, PIP, {"dependabot"}),
    "actions bump": ("pull_request", BOT, BOT, ACTIONS, set()),
    "person pushes to pip bump": (
        "pull_request",
        "me",
        BOT,
        PIP,
        {"dependabot", "dependabot-secrets"},
    ),
    "person pushes to actions bump": (
        "pull_request",
        "me",
        BOT,
        ACTIONS,
        {"dependabot", "dependabot-secrets"},
    ),
    "person copies pip branch name": ("pull_request", "me", "me", PIP, {"main"}),
    "person copies actions branch name": (
        "pull_request",
        "me",
        "me",
        ACTIONS,
        {"main"},
    ),
    "dependabot pushes to person's PR": (
        "pull_request",
        BOT,
        "me",
        ACTIONS,
        {"dependabot", "dependabot-secrets"},
    ),
    "push by person": ("push", "me", "", "main", {"main"}),
    "push by dependabot": ("push", BOT, "", PIP, {"dependabot"}),
    "person pushes to bot branch": (
        "push",
        "me",
        "",
        ACTIONS,
        {"dependabot", "dependabot-secrets"},
    ),
}


def load_jobs(filename):
    return yaml.safe_load((WORKFLOWS / filename).read_text())["jobs"]


def runs(job, event, actor, author, branch):
    """Evaluate a job's `if:` for one scenario."""
    expr = job["if"].removeprefix("${{").removesuffix("}}").strip()
    expr = expr.replace("!=", "<>").replace("!", " not ").replace("<>", "!=")
    expr = expr.replace("&&", " and ").replace("||", " or ")
    github = SimpleNamespace(
        actor=actor,
        event_name=event,
        head_ref=branch if event == "pull_request" else "",
        ref_name="1/merge" if event == "pull_request" else branch,
        event=SimpleNamespace(
            pull_request=SimpleNamespace(user=SimpleNamespace(login=author))
        ),
    )
    env = {"__builtins__": {}, "github": github, "startsWith": str.startswith}
    return bool(eval(expr, env))


@pytest.mark.parametrize("filename", MAIN_JOBS)
@pytest.mark.parametrize("name", SCENARIOS)
def test_right_jobs_run(filename, name):
    *context, expected = SCENARIOS[name]
    jobs = load_jobs(filename)
    ran = {
        "main" if job_id == MAIN_JOBS[filename] else job_id
        for job_id, job in jobs.items()
        if runs(job, *context)
    }
    assert ran == {j for j in expected if j == "main" or j in jobs}


@pytest.mark.parametrize("filename", MAIN_JOBS)
def test_dependabot_job_has_no_credentials(filename):
    job = load_jobs(filename)["dependabot"]
    assert job["permissions"] == {"contents": "read"}
    assert "environment" not in job
    text = str(job)
    for banned in ("secrets.", "AWS_ROLE_ARN", "configure-aws-credentials"):
        assert banned not in text


def test_secrets_scan_runs_no_pr_code_and_has_no_oidc():
    job = load_jobs("python-ci.yml")["dependabot-secrets"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "read"}
    assert not any("run" in step for step in job["steps"])
