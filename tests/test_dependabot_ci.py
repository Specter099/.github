"""Dependabot's dependency bumps must be tested, and never with AWS access."""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
MAIN_JOBS = {
    "python-ci.yml": "ci",
    "cdk-review.yml": "review",
    "static-site-review.yml": "review",
}
BRANCH = "github.head_ref || github.ref_name"


def load_jobs(filename):
    return yaml.safe_load((WORKFLOWS / filename).read_text())["jobs"]


@pytest.mark.parametrize("filename", MAIN_JOBS)
def test_job_with_oidc_never_runs_for_dependabot(filename):
    job = load_jobs(filename)[MAIN_JOBS[filename]]
    assert job["permissions"]["id-token"] == "write"
    assert job["if"] == (
        "${{ github.actor != 'dependabot[bot]' && "
        "github.event.pull_request.user.login != 'dependabot[bot]' && "
        f"!startsWith({BRANCH}, 'dependabot/') }}}}"
    )


@pytest.mark.parametrize("filename", MAIN_JOBS)
def test_dependabot_job_skips_only_github_actions_bumps(filename):
    assert load_jobs(filename)["dependabot"]["if"] == (
        "${{ (github.actor == 'dependabot[bot]' || "
        "github.event.pull_request.user.login == 'dependabot[bot]' || "
        f"startsWith({BRANCH}, 'dependabot/')) && "
        f"!startsWith({BRANCH}, 'dependabot/github_actions/') }}}}"
    )


@pytest.mark.parametrize("filename", MAIN_JOBS)
def test_dependabot_job_has_no_credentials(filename):
    job = load_jobs(filename)["dependabot"]
    assert job["permissions"] == {"contents": "read"}
    assert "environment" not in job
    text = str(job)
    for banned in ("secrets.", "AWS_ROLE_ARN", "configure-aws-credentials"):
        assert banned not in text


@pytest.mark.parametrize("filename", MAIN_JOBS)
def test_no_other_job_can_run_unguarded(filename):
    assert set(load_jobs(filename)) == {MAIN_JOBS[filename], "dependabot"}
