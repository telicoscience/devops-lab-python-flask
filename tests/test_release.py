from pathlib import Path

import pytest
import yaml

from scripts.release_gate import eligible

ROOT = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
ENV = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main",
           GITHUB_SHA="merged", GITHUB_REPOSITORY="example/lab")


@pytest.fixture
def responses():
    return {
        "repos/example/lab/branches/main": {"commit": {"sha": "merged"}},
        "repos/example/lab/commits/merged/pulls": [{"number": 7}],
        "repos/example/lab/pulls/7": {
            "merged": True, "merge_commit_sha": "merged", "user": {"id": 1},
            "base": {"ref": "main", "repo": {"full_name": "example/lab"}},
            "head": {"sha": "reviewed"}, "changed_files": 1,
            "merged_at": "2026-01-02T00:00:00Z",
        },
        "repos/example/lab/pulls/7/files": [{"filename": "wsgi.py"}],
        "repos/example/lab/pulls/7/reviews": [{
            "user": {"id": 2}, "author_association": "COLLABORATOR",
            "state": "APPROVED", "commit_id": "reviewed",
            "submitted_at": "2026-01-01T00:00:00Z",
        }],
    }


@pytest.mark.parametrize("event", [
    "pull_request", "push", "pull_request_target"
])
def test_untrusted_events_never_query_github(event):
    assert not eligible(dict(ENV, GITHUB_EVENT_NAME=event), pytest.fail)


def test_wrong_ref():
    assert not eligible(dict(ENV, GITHUB_REF="refs/heads/dev"), pytest.fail)


def test_docs_only(responses):
    responses["repos/example/lab/pulls/7/files"] = [
        {"filename": "docs/roadmap.md"}]
    assert not eligible(ENV, responses.__getitem__)


@pytest.mark.parametrize("change", [
    {"commit_id": "stale"}, {"state": "DISMISSED"}, {"user": {"id": 1}},
    {"author_association": "NONE"}, {"state": "CHANGES_REQUESTED"},
    {"submitted_at": "2026-01-03T00:00:00Z"},
])
def test_unapproved(responses, change):
    responses["repos/example/lab/pulls/7/reviews"][0].update(change)
    assert not eligible(ENV, responses.__getitem__)


def test_reviewed_runtime_only(responses):
    assert eligible(ENV, responses.__getitem__)
    responses["repos/example/lab/branches/main"]["commit"]["sha"] = "newer"
    assert not eligible(ENV, responses.__getitem__)


def test_workflow_boundaries():
    ci = (ROOT / "ci.yml").read_text()
    release = (ROOT / "main.yml").read_text()
    checks = yaml.load(ci, Loader=yaml.BaseLoader)
    policy = yaml.load(release, Loader=yaml.BaseLoader)
    assert set(checks["on"]) == {"pull_request", "push"}
    assert checks["permissions"] == {"contents": "read"}
    assert "permissions" not in checks["jobs"]["test"]
    for forbidden in ("secrets.", "id-token", "aws-actions", "docker push",
                      "environment:", "pull_request_target"):
        assert forbidden not in ci
    assert list(policy["on"]) == ["workflow_dispatch"]
    jobs = policy["jobs"]
    assert set(jobs) == {"verify", "deploy"}
    assert jobs["deploy"]["needs"] == "verify"
    assert jobs["deploy"]["environment"] == "Production"
    assert jobs["deploy"]["if"].startswith("false && ")
    assert jobs["deploy"]["permissions"] == {"contents": "read"}
    assert "id-token" not in release
    assert "secrets." not in str(jobs["verify"])
    assert "python scripts/release_gate.py" in str(jobs["verify"])
    for job in jobs.values():
        assert "refs/heads/main" in job["if"]
        assert "workflow_dispatch" in job["if"]


def test_direct_push_has_no_review(responses):
    responses["repos/example/lab/commits/merged/pulls"] = []
    assert not eligible(ENV, responses.__getitem__)


def test_incomplete_file_list(responses):
    responses["repos/example/lab/pulls/7"]["changed_files"] = 2
    assert not eligible(ENV, responses.__getitem__)
