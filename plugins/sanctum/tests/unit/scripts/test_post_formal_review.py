"""post_formal_review.py posts one formal review, not loose comments.

/pr-review fell back to plain PR comments whenever GitHub refused a second
review: a pending draft review by the same user blocks creating one. Lines
outside the diff also fell back, to a general comment. GitHub's GraphQL API
adds threads to a pending review by id and takes file-level threads, and
GitLab publishes draft notes as a batch with a reviewer state, so both can
carry every finding in one review.

The fake runner stands in for the gh and glab processes. It records every
call, so each test can assert what reached the platform.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "post_formal_review.py"
_spec = importlib.util.spec_from_file_location("post_formal_review", SCRIPT)
assert _spec and _spec.loader
pfr = importlib.util.module_from_spec(_spec)
# A dataclass resolves its module through sys.modules while the class builds.
sys.modules[_spec.name] = pfr
_spec.loader.exec_module(pfr)

PATCH = "@@ -1,3 +1,4 @@\n a\n+b\n c\n d\n"


class FakeCLI:
    """Answer gh and glab calls from a table, and record what was sent."""

    def __init__(self, responder: Callable[[list[str], dict[str, Any] | None], Any]):
        self.responder = responder
        self.calls: list[tuple[list[str], dict[str, Any] | None]] = []

    def __call__(self, argv: list[str], stdin: str | None = None) -> str:
        payload = json.loads(stdin) if stdin else None
        self.calls.append((argv, payload))
        answer = self.responder(argv, payload)
        return answer if isinstance(answer, str) else json.dumps(answer)

    def graphql(self, word: str) -> list[dict[str, Any]]:
        return [p for a, p in self.calls if p and word in p.get("query", "")]


def _github(
    *,
    author: str = "bob",
    pending: list[dict[str, Any]] | None = None,
    state: str = "OPEN",
    threads: list[dict[str, Any]] | None = None,
    later_threads: list[list[dict[str, Any]]] | None = None,
) -> FakeCLI:
    """``threads`` is the first page of review threads, ``later_threads``
    the pages after it, each reached by the cursor the one before returns.
    """
    pages = [threads or [], *(later_threads or [])]

    def thread_page(index: int) -> dict[str, Any]:
        more = index + 1 < len(pages)
        return {
            "pageInfo": {
                "hasNextPage": more,
                "endCursor": f"cursor-{index + 1}" if more else None,
            },
            "nodes": pages[index],
        }

    def respond(argv: list[str], payload: dict[str, Any] | None) -> Any:
        if argv[:3] == ["gh", "api", "user"]:
            return "alice\n"
        if argv[:2] == ["gh", "api"] and "/files" in argv[2]:
            return [{"filename": "src/app.py", "patch": PATCH}]
        query = (payload or {}).get("query", "")
        if "pullRequest(number" in query:
            assert payload is not None
            pull: dict[str, Any]
            if "after: $after" in query:
                cursor = payload["variables"]["after"]
                pull = {"reviewThreads": thread_page(int(cursor.split("-")[1]))}
            else:
                pull = {
                    "id": "PR_1",
                    "headRefOid": "abc123",
                    "author": {"login": author},
                    "state": state,
                    "reviews": {"nodes": pending or []},
                    "reviewThreads": thread_page(0),
                }
            return {"data": {"repository": {"pullRequest": pull}}}
        if "addPullRequestReview(" in query:
            return {
                "data": {"addPullRequestReview": {"pullRequestReview": {"id": "R_new"}}}
            }
        if "addPullRequestReviewThread" in query:
            return {"data": {"addPullRequestReviewThread": {"thread": {"id": "T"}}}}
        if "submitPullRequestReview" in query:
            return {
                "data": {
                    "submitPullRequestReview": {
                        "pullRequestReview": {
                            "url": "https://x/review",
                            "state": "CHANGES_REQUESTED",
                        }
                    }
                }
            }
        raise AssertionError(f"unexpected call {argv} {query[:60]}")

    return FakeCLI(respond)


def _findings(*items: tuple[str, str, str, int | None]) -> list[Any]:
    return [
        pfr.Finding(id=i, severity=s, path=p, line=n, body=f"body {i}")
        for i, s, p, n in items
    ]


class TestChooseEvent:
    @pytest.mark.parametrize(
        ("severities", "own", "event"),
        [
            (["blocking", "suggestion"], False, "REQUEST_CHANGES"),
            (["critical"], False, "REQUEST_CHANGES"),
            (["important"], False, "COMMENT"),
            (["suggestion"], False, "APPROVE"),
            (["important", "suggestion"], False, "COMMENT"),
            ([], False, "APPROVE"),
            (["blocking"], True, "COMMENT"),
            ([], True, "COMMENT"),
        ],
    )
    def test_event_follows_severity_and_authorship(
        self, severities: list[str], own: bool, event: str
    ) -> None:
        findings = [pfr.Finding("x", s, "a.py", 1, "b") for s in severities]
        assert pfr.choose_event(findings, own_pr=own) == event


class TestGitHub:
    def test_one_review_carries_line_and_file_threads_then_is_submitted(self) -> None:
        cli = _github()
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(
                findings=_findings(
                    ("B1", "blocking", "src/app.py", 2),
                    ("S1", "suggestion", "src/app.py", 40),
                ),
                summary="Summary",
                pending="abort",
            ),
        )
        assert result["status"] == "submitted"
        threads = [p["variables"] for p in cli.graphql("addPullRequestReviewThread")]
        assert threads[0]["subjectType"] == "LINE" and threads[0]["line"] == 2
        assert threads[1]["subjectType"] == "FILE" and "line" not in threads[1]
        assert "line 40" in threads[1]["body"]
        assert all(t["pullRequestReviewId"] == "R_new" for t in threads)
        submit = cli.graphql("submitPullRequestReview")[0]["variables"]
        assert submit["event"] == "REQUEST_CHANGES"
        assert not any("pr comment" in " ".join(a) for a, _ in cli.calls)

    def test_a_finding_in_a_file_the_pr_does_not_touch_goes_in_the_body(self) -> None:
        cli = _github()
        pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(
                findings=_findings(("S2", "important", "docs/other.md", 3)),
                summary="Summary",
                pending="abort",
            ),
        )
        assert cli.graphql("addPullRequestReviewThread") == []
        body = cli.graphql("submitPullRequestReview")[0]["variables"]["body"]
        assert "docs/other.md:3" in body and "body S2" in body
        assert "S2 (important)" in body

    def test_an_own_pr_is_submitted_as_a_comment(self) -> None:
        cli = _github(author="alice")
        pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(
                findings=_findings(("B1", "blocking", "src/app.py", 2)),
                summary="s",
                pending="abort",
            ),
        )
        assert (
            cli.graphql("submitPullRequestReview")[0]["variables"]["event"] == "COMMENT"
        )

    def test_a_pending_draft_stops_the_review_by_default(self) -> None:
        """Submitting would publish the reviewer's own unsent comments."""
        draft = {
            "id": "R_draft",
            "author": {"login": "alice"},
            "comments": {"totalCount": 3},
        }
        cli = _github(pending=[draft])
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(
                findings=_findings(("B1", "blocking", "src/app.py", 2)),
                summary="s",
                pending="abort",
            ),
        )
        assert result == {
            "status": "pending-draft",
            "review_id": "R_draft",
            "draft_comments": 3,
        }
        assert cli.graphql("addPullRequestReview") == []
        assert cli.graphql("submitPullRequestReview") == []

    def test_join_adds_to_the_pending_draft_and_submits_it(self) -> None:
        draft = {
            "id": "R_draft",
            "author": {"login": "alice"},
            "comments": {"totalCount": 3},
        }
        cli = _github(pending=[draft])
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(
                findings=_findings(("B1", "blocking", "src/app.py", 2)),
                summary="s",
                pending="join",
            ),
        )
        assert result["status"] == "submitted"
        assert cli.graphql("addPullRequestReview(") == []
        thread = cli.graphql("addPullRequestReviewThread")[0]["variables"]
        assert thread["pullRequestReviewId"] == "R_draft"
        submit = cli.graphql("submitPullRequestReview")[0]["variables"]
        assert submit["pullRequestReviewId"] == "R_draft"

    def test_another_users_pending_review_does_not_block(self) -> None:
        other = {
            "id": "R_x",
            "author": {"login": "carol"},
            "comments": {"totalCount": 1},
        }
        cli = _github(pending=[other])
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=pfr.ReviewRequest(findings=[], summary="s", pending="abort"),
        )
        assert result["status"] == "submitted"
        assert cli.graphql("addPullRequestReview(")


def _gitlab(
    *,
    author: str = "bob",
    drafts: list[dict[str, Any]] | None = None,
    diff_pages: list[list[dict[str, Any]]] | None = None,
    state: str = "opened",
    discussions: list[dict[str, Any]] | None = None,
) -> FakeCLI:
    mr = {"author": {"username": author}, "web_url": "https://gl/mr/7", "state": state}
    versions = [
        {"base_commit_sha": "b", "head_commit_sha": "h", "start_commit_sha": "s"}
    ]
    diffs = [{"new_path": "src/app.py", "old_path": "src/app.py", "diff": PATCH}]
    # (method, path suffix) -> answer; the first match wins.
    table: list[tuple[str, str, Any]] = [
        ("GET", "user", {"username": "alice"}),
        ("GET", "/versions", versions),
        ("GET", "/diffs", diffs),
        ("GET", "/draft_notes", drafts or []),
        ("GET", "/discussions", discussions or []),
        ("POST", "/draft_notes", {"id": 1}),
        ("POST", "/bulk_publish", ""),
        ("POST", "/approve", {"approved": True}),
        ("GET", "/merge_requests/7", mr),
    ]

    def respond(argv: list[str], payload: dict[str, Any] | None) -> Any:
        target = next(
            (a for a in argv[2:] if a.startswith("projects/") or a == "user"), ""
        )
        path, _, query = target.partition("?")
        method = argv[argv.index("-X") + 1] if "-X" in argv else "GET"
        if diff_pages is not None and path.endswith("/diffs"):
            page = int(dict(p.split("=") for p in query.split("&"))["page"])
            return diff_pages[page - 1] if page <= len(diff_pages) else []
        for want_method, suffix, answer in table:
            if method == want_method and path.endswith(suffix):
                return answer
        raise AssertionError(f"unexpected call {argv}")

    return FakeCLI(respond)


def _posted(cli: FakeCLI, suffix: str) -> list[dict[str, Any]]:
    return [
        p or {}
        for a, p in cli.calls
        if any(x.endswith(suffix) for x in a)
        and "-X" in a
        and a[a.index("-X") + 1] == "POST"
    ]


class TestGitLab:
    def test_drafts_are_published_with_requested_changes(self) -> None:
        cli = _gitlab()
        result = pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(
                findings=_findings(
                    ("B1", "blocking", "src/app.py", 2),
                    ("S1", "suggestion", "src/app.py", 40),
                ),
                summary="Summary",
                pending="abort",
            ),
        )
        assert result["status"] == "submitted"
        drafts = _posted(cli, "/draft_notes")
        assert drafts[0]["position"]["position_type"] == "text"
        assert drafts[0]["position"]["new_line"] == 2
        assert drafts[0]["position"]["head_sha"] == "h"
        assert drafts[1]["position"]["position_type"] == "file"
        publish = _posted(cli, "/bulk_publish")[0]
        assert publish["reviewer_state"] == "requested_changes"
        assert publish["note"].startswith("Summary")
        assert _posted(cli, "/approve") == []

    def test_a_clean_mr_by_someone_else_is_approved(self) -> None:
        cli = _gitlab()
        pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(findings=[], summary="s", pending="abort"),
        )
        assert _posted(cli, "/bulk_publish")[0]["reviewer_state"] == "reviewed"
        assert len(_posted(cli, "/approve")) == 1

    def test_an_own_mr_is_never_approved(self) -> None:
        cli = _gitlab(author="alice")
        pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(findings=[], summary="s", pending="abort"),
        )
        assert _posted(cli, "/approve") == []

    def test_existing_drafts_stop_the_review_by_default(self) -> None:
        """bulk_publish publishes every draft the user has on the MR."""
        cli = _gitlab(drafts=[{"id": 9}, {"id": 10}])
        result = pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(findings=[], summary="s", pending="abort"),
        )
        assert result == {"status": "pending-draft", "draft_comments": 2}
        assert _posted(cli, "/draft_notes") == []
        assert _posted(cli, "/bulk_publish") == []

    def test_the_project_path_is_url_encoded(self) -> None:
        cli = _gitlab()
        pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(findings=[], summary="s", pending="abort"),
        )
        assert any(
            "projects/grp%2Fproj/merge_requests/7" in " ".join(a) for a, _ in cli.calls
        )


class TestGitLabDiffPaging:
    def test_a_finding_in_a_file_on_the_second_diffs_page_is_posted_inline(
        self,
    ) -> None:
        """GitLab pages /diffs; a file past page 1 must still get a draft note."""
        first = [
            {"new_path": f"src/f{n}.py", "old_path": f"src/f{n}.py", "diff": PATCH}
            for n in range(100)
        ]
        second = [{"new_path": "src/late.py", "old_path": "src/late.py", "diff": PATCH}]
        cli = _gitlab(diff_pages=[first, second])
        pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=pfr.ReviewRequest(
                findings=_findings(("I1", "important", "src/late.py", 2)),
                summary="Summary",
                pending="abort",
            ),
        )
        drafts = _posted(cli, "/draft_notes")
        assert [d["position"]["new_path"] for d in drafts] == ["src/late.py"]
        assert (
            "outside the changed files" not in _posted(cli, "/bulk_publish")[0]["note"]
        )


class TestLoadFindings:
    def test_an_unknown_severity_is_rejected_with_a_nonzero_exit(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A label such as 'high' must not fall through to an APPROVE verdict."""

        def no_platform_call(argv: list[str], stdin: str | None = None) -> str:
            raise AssertionError(f"reached the platform: {argv}")

        monkeypatch.setattr(pfr, "run_cli", no_platform_call)
        findings = tmp_path / "f.json"
        findings.write_text(
            json.dumps(
                [
                    {
                        "id": "X",
                        "severity": "high",
                        "path": "a.py",
                        "line": 1,
                        "body": "b",
                    }
                ]
            )
        )
        with pytest.raises(SystemExit) as exit_info:
            pfr.main(
                [
                    "--platform",
                    "github",
                    "--repo",
                    "o/r",
                    "--pr",
                    "7",
                    "--findings",
                    str(findings),
                ]
            )
        assert exit_info.value.code != 0
        assert "high" in capsys.readouterr().err

    def test_a_known_severity_in_any_case_is_accepted(self, tmp_path: Path) -> None:
        findings = tmp_path / "f.json"
        findings.write_text(
            json.dumps(
                [
                    {
                        "id": "X",
                        "severity": "Critical",
                        "path": "a.py",
                        "line": 1,
                        "body": "b",
                    }
                ]
            )
        )
        assert pfr._load_findings(str(findings))[0].severity == "critical"


class TestCommandLine:
    def test_a_pending_draft_exits_3_and_names_the_rerun_flag(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        draft = {
            "id": "R_draft",
            "author": {"login": "alice"},
            "comments": {"totalCount": 3},
        }
        monkeypatch.setattr(pfr, "run_cli", _github(pending=[draft]))
        findings = tmp_path / "f.json"
        findings.write_text(json.dumps([]))
        code = pfr.main(
            [
                "--platform",
                "github",
                "--repo",
                "o/r",
                "--pr",
                "7",
                "--findings",
                str(findings),
            ]
        )
        assert code == 3
        assert "--pending join" in capsys.readouterr().err


def test_main_reports_cli_failure_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failing gh call escaped main as a traceback, possibly mid-post (SAN-10)."""

    findings = tmp_path / "f.json"
    findings.write_text(
        json.dumps(
            [
                {
                    "id": "X",
                    "severity": "critical",
                    "path": "a.py",
                    "line": 1,
                    "body": "b",
                }
            ]
        )
    )

    def failing(argv, stdin=None):
        raise subprocess.CalledProcessError(1, argv, stderr="HTTP 502")

    monkeypatch.setattr(pfr, "run_cli", failing)
    rc = pfr.main(
        [
            "--platform",
            "github",
            "--repo",
            "o/r",
            "--pr",
            "7",
            "--findings",
            str(findings),
        ]
    )
    assert rc != 0
    assert "HTTP 502" in capsys.readouterr().err


class TestInlineCommentShape:
    """An inline comment opens on the defect, not on a severity header.

    The id and severity live in the summary review. A header at the top
    of every inline comment pushed the fact below the fold, and long
    agent review comments are resolved less often (arXiv 2607.21997).
    """

    @pytest.mark.parametrize("severity", ["blocking", "critical", "important"])
    def test_a_required_finding_posts_its_body_alone(self, severity: str) -> None:
        finding = pfr.Finding("B1", severity, "a.py", 3, "  `f` drops the row.\n")
        assert finding.text() == "`f` drops the row."

    def test_a_suggestion_is_marked_optional(self) -> None:
        finding = pfr.Finding("G1", "suggestion", "a.py", 3, "Rename `x`.")
        assert finding.text() == "optional: Rename `x`."


def _request(*findings: Any) -> Any:
    return pfr.ReviewRequest(findings=list(findings), summary="s", pending="abort")


class TestClosedTarget:
    """A suggestion on a merged MR cannot be applied: its branch is gone.

    Reviews of a stacked set posted suggestions minutes after two of the
    MRs merged. Each fix then needed a follow-up MR from the target.
    """

    def test_a_merged_github_pr_gets_no_review(self) -> None:
        cli = _github(state="MERGED")
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result == {"status": "not-open", "state": "MERGED"}
        assert cli.graphql("addPullRequestReview(") == []

    @pytest.mark.parametrize("state", ["merged", "closed"])
    def test_a_gitlab_mr_that_is_not_open_gets_no_drafts(self, state: str) -> None:
        cli = _gitlab(state=state)
        result = pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result == {"status": "not-open", "state": state}
        assert _posted(cli, "/draft_notes") == []
        assert _posted(cli, "/bulk_publish") == []

    def test_not_open_exits_4_and_says_to_open_a_follow_up(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(pfr, "run_cli", _github(state="MERGED"))
        findings = tmp_path / "f.json"
        findings.write_text(json.dumps([]))
        code = pfr.main(
            [
                "--platform",
                "github",
                "--repo",
                "o/r",
                "--pr",
                "7",
                "--findings",
                str(findings),
            ]
        )
        assert code == 4
        assert "follow-up" in capsys.readouterr().err


def _gl_thread(path: str, line: int, *, resolved: bool = False) -> dict[str, Any]:
    return {
        "id": "d1",
        "notes": [
            {
                "author": {"username": "carol"},
                "resolvable": True,
                "resolved": resolved,
                "position": {"new_path": path, "new_line": line},
            }
        ],
    }


def _gh_thread(path: str, line: int, *, resolved: bool = False) -> dict[str, Any]:
    return {
        "id": "T1",
        "isResolved": resolved,
        "path": path,
        "line": line,
        "comments": {"nodes": [{"author": {"login": "carol"}}]},
    }


class TestOverlap:
    """A second reviewer, or a second session on the same account, posted
    suggestions on lines that already carried one. The author then had to
    pick between two fixes for one defect.
    """

    def test_a_github_finding_on_an_open_thread_stops_the_review(self) -> None:
        cli = _github(threads=[_gh_thread("src/app.py", 2)])
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result == {
            "status": "overlap",
            "overlaps": [{"finding": "B1", "thread": "T1", "author": "carol"}],
        }
        assert cli.graphql("addPullRequestReview(") == []

    def test_a_github_thread_past_the_first_page_still_stops_the_review(
        self,
    ) -> None:
        """GitHub returns review threads 100 at a time. A PR with more than
        100 had the open thread on a later page, which the guard never read.
        """
        filler = [_gh_thread("src/other.py", n, resolved=True) for n in range(100)]
        cli = _github(threads=filler, later_threads=[[_gh_thread("src/app.py", 2)]])
        result = pfr.post_github(
            cli,
            repo="o/r",
            pr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result == {
            "status": "overlap",
            "overlaps": [{"finding": "B1", "thread": "T1", "author": "carol"}],
        }
        assert [p["variables"]["after"] for p in cli.graphql("after: $after")] == [
            "cursor-1"
        ]

    def test_a_gitlab_finding_on_an_open_thread_stops_the_review(self) -> None:
        cli = _gitlab(discussions=[_gl_thread("src/app.py", 2)])
        result = pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result == {
            "status": "overlap",
            "overlaps": [{"finding": "B1", "thread": "d1", "author": "carol"}],
        }
        assert _posted(cli, "/draft_notes") == []

    def test_a_resolved_thread_or_another_line_does_not_count(self) -> None:
        cli = _gitlab(
            discussions=[
                _gl_thread("src/app.py", 2, resolved=True),
                _gl_thread("src/app.py", 3),
            ]
        )
        result = pfr.post_gitlab(
            cli,
            project="grp/proj",
            mr=7,
            request=_request(*_findings(("B1", "blocking", "src/app.py", 2))),
        )
        assert result["status"] == "submitted"

    def test_overlap_post_posts_anyway(self) -> None:
        cli = _github(threads=[_gh_thread("src/app.py", 2)])
        request = pfr.ReviewRequest(
            findings=_findings(("B1", "blocking", "src/app.py", 2)),
            summary="s",
            pending="abort",
            overlap="post",
        )
        assert (
            pfr.post_github(cli, repo="o/r", pr=7, request=request)["status"]
            == "submitted"
        )

    def test_overlap_exits_5_and_names_the_flag(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            pfr, "run_cli", _github(threads=[_gh_thread("src/app.py", 2)])
        )
        findings = tmp_path / "f.json"
        findings.write_text(
            json.dumps(
                [
                    {
                        "id": "B1",
                        "severity": "blocking",
                        "path": "src/app.py",
                        "line": 2,
                        "body": "b",
                    }
                ]
            )
        )
        code = pfr.main(
            [
                "--platform",
                "github",
                "--repo",
                "o/r",
                "--pr",
                "7",
                "--findings",
                str(findings),
            ]
        )
        assert code == 5
        assert "--overlap post" in capsys.readouterr().err
