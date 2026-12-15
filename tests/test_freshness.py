"""The daily freshness check: the wiring of freshness.yml.

The check runs through the organisation's workflow and action, which prove
themselves there. What can go wrong here is the call: a trigger that is not a
schedule, a permission beyond issues, an artifact the report does not expect,
a job that runs for a workflow_run of another repository, or a run after the
release that comes of a manual dispatch of the release workflow.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "freshness.yml").read_text("utf-8")
ORG = "benethos-hub/.github/"


def _step(name: str) -> str:
    return WORKFLOW.split(f"- name: {name}\n", 1)[1].split("\n      - ", 1)[0]


def _job(name: str) -> str:
    return WORKFLOW.split(f"\n  {name}:\n", 1)[1].split("\n\n  ", 1)[0]


def test_it_runs_on_a_schedule_after_a_release_and_by_hand_only():
    on = WORKFLOW.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "schedule:" in on
    assert "workflow_dispatch:" in on
    assert "push" not in on
    assert "pull_request" not in on


def test_the_run_after_a_release_waits_for_the_workflow_of_that_name():
    """The workflow is named as its name: reads, Release."""
    on = WORKFLOW.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_run:\n    workflows: [Release]\n    types: [completed]" in on
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8")
    assert release.startswith("name: Release\n")


def test_the_newest_job_is_the_organisations_ready_made_one():
    """The suite is offline, so the action runs the tests alone, on the
    dev group that holds the test tools."""
    step = _step("Test the newest versions allowed")
    assert f"uses: {ORG}actions/python/freshness-newest@main" in step
    assert "groups: dev" in step
    assert "check:" not in step, "nothing to check against a live service"
    assert "extras:" not in step, "the tools are a dependency group, not an extra"


def test_the_artifact_is_named_as_the_report_expects():
    """freshness-<job>, named in extra-jobs, from the folder the action fills."""
    assert "findings: ${{ runner.temp }}/freshness/newest" in _step(
        "Test the newest versions allowed"
    )
    upload = _step("Leave the result for the report")
    assert "name: freshness-newest" in upload
    assert "path: ${{ runner.temp }}/freshness/newest" in upload


def test_the_report_is_the_organisations_and_knows_the_job():
    job = _job("freshness")
    assert f"uses: {ORG}.github/workflows/freshness.yml@main" in job
    assert "needs: newest" in job
    assert "extra-jobs: newest" in job
    assert "!cancelled()" in job, "a dead job is a line in the report"


def test_the_index_job_stays_off():
    """Not a package: there is nothing to install from an index."""
    assert "index:" not in WORKFLOW
    assert "alarm-title" not in WORKFLOW
    assert WORKFLOW.count("issue-title") == 1


def test_the_run_after_a_release_watches_the_release_event_of_this_repository():
    """A workflow_run of another repository or of a manual dispatch of the
    release workflow must not start a run here. Both jobs carry the guard."""
    for name in ("newest", "freshness"):
        job = _job(name)
        assert "github.event_name != 'workflow_run' ||" in job, name
        assert (
            "(github.event.workflow_run.head_repository.full_name"
            " == github.repository" in job
        ), name
        assert "github.event.workflow_run.event == 'release'" in job, name


def test_it_can_write_issues_and_nothing_else():
    assert "contents: write" not in WORKFLOW
    assert WORKFLOW.count("issues: write") == 1
    assert re.search(r"(?m)^permissions:\n  contents: read$", WORKFLOW)
