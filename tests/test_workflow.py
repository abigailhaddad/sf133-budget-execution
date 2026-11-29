"""The email workflow uses topic-mail's shared pieces, pinned to one commit: the send-mode action builds the email
step's arguments, and the notify workflow opens an issue when a real run (schedule, workflow_run, or a draft
dispatch) fails or is cancelled; dry-run and example dispatches are tests and open no issue (topic-mail's own tests
cover that rule)."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF_PATH = ROOT / ".github" / "workflows" / "sf133_digest.yml"
WF = yaml.safe_load(WF_PATH.read_text())
NOTIFY = WF["jobs"]["notify"]
PIN = "3d09370028740339283578e4c96206193b0f730a"


def test_topic_mail_is_pinned_to_one_commit_everywhere():
    text = WF_PATH.read_text() + (ROOT / "requirements-digest.txt").read_text() + (ROOT / "requirements.txt").read_text()
    refs = re.findall(r"abigailhaddad/topic-mail[^\s@]*@(\S+)", text)
    assert refs and set(refs) == {PIN}, refs


def test_email_step_uses_send_mode_with_the_default_rules():
    step = next(s for s in WF["jobs"]["digest"]["steps"] if s.get("name") == "Build the email")
    assert step["uses"] == f"abigailhaddad/topic-mail/.github/actions/send-mode@{PIN}"
    w = step["with"]
    assert w["run"].startswith("python -m sf133_digest.run ") and "${{" not in w["run"]
    assert (w["example"], w["mode"], w["send-enabled"], w["preview-to"]) == (
        "${{ inputs.example }}", "${{ inputs.mode }}", "${{ vars.SEND_ENABLED }}", "${{ secrets.PREVIEW_TO }}")
    assert step["env"]["MONTH"] == "${{ inputs.month }}"
    # every other option at its default: automatic events are schedule and workflow_run, as this workflow's triggers
    assert set(w) == {"run", "example", "mode", "send-enabled", "preview-to"}


def test_notify_job_calls_topic_mail_after_the_main_job():
    assert NOTIFY["needs"] == "digest" and NOTIFY["if"] == "always()"
    assert NOTIFY["uses"] == f"abigailhaddad/topic-mail/.github/workflows/notify.yml@{PIN}"
    assert NOTIFY["permissions"] == {"issues": "write"}
    assert WF["permissions"]["contents"] == "write"          # the workflow's own permissions are unchanged
    assert NOTIFY["with"] == {"result": "${{ needs.digest.result }}", "title": "SF-133 email run failed",
                              "example": "${{ inputs.example == true }}", "mode": "${{ inputs.mode || '' }}",
                              "show_event": True}


def test_digest_is_skipped_not_failed_when_the_refresh_failed():
    # a skipped digest is not "failure" or "cancelled", so notify opens nothing; the refresh's workflow reports it
    assert WF["jobs"]["digest"]["if"] == "github.event_name != 'workflow_run' || github.event.workflow_run.conclusion == 'success'"
