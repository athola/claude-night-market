#!/usr/bin/env python3
"""Post /pr-review findings as one formal review on GitHub or GitLab.

The review the platform records as a review, with a verdict, rather than a
scatter of PR comments. GitHub: a pending review gets one thread per
finding (on its diff line, or on the file when the line is outside the
diff), then is submitted with APPROVE, COMMENT or REQUEST_CHANGES. GitLab:
one draft note per finding, published together with a reviewer state, plus
an approval when nothing needs fixing.

A pending draft review the reviewer already has on the PR blocks a second
one on GitHub, and GitLab's bulk publish sends every draft the user holds.
Either way, finishing the review would publish comments the reviewer has
not sent. The default is to stop and report the draft (exit 3). Rerun with
``--pending join`` to add these findings to it and submit them together.

A merged or closed PR gets nothing (exit 4): a suggestion there cannot be
applied, so the fix needs a follow-up PR from the target branch. A finding
on a line that already carries an unresolved thread, from anyone, stops the
review (exit 5) so the reviewer reads that thread first. Rerun with
``--overlap post`` to post anyway.

Findings file: a JSON list of ``{id, severity, path, line, body}``, where
severity is one of blocking, critical, important, suggestion and ``line``
may be null for a file-level finding.

Usage (one command each, wrapped here):
    post_formal_review.py --platform github --repo OWNER/REPO --pr N
        --findings findings.json [--summary summary.md] [--pending join]
        [--overlap post]
    post_formal_review.py --platform gitlab --project GROUP/PROJECT --pr N
        --findings findings.json [--summary summary.md] [--pending join]
        [--overlap post]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

Runner = Callable[..., str]
Spans = dict[str, list[tuple[int, int]]]

_REQUEST_CHANGES = {"blocking", "critical"}
_SEVERITIES = {"blocking", "critical", "important", "suggestion"}
_GITLAB_PAGE = 100
_HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.M)


@dataclass(frozen=True)
class ReviewRequest:
    """What to post: the findings, the review body, and the draft policy.

    ``pending`` is ``abort`` (stop when a draft of yours exists) or ``join``.
    ``overlap`` is ``abort`` (stop when a finding lands on a line with an
    unresolved thread) or ``post``.
    """

    findings: list[Finding]
    summary: str
    pending: str
    overlap: str = "abort"


@dataclass(frozen=True)
class Finding:
    """One review finding, anchored to a file and, when known, a line."""

    id: str
    severity: str
    path: str
    line: int | None
    body: str

    def text(self) -> str:
        """Render the inline comment: the finding, opening on the defect.

        The summary review carries the id and severity. Only a suggestion
        is labeled here, so the author can tell it is not required.
        """
        body = self.body.strip()
        return f"optional: {body}" if self.severity == "suggestion" else body


def run_cli(argv: list[str], stdin: str | None = None) -> str:
    """Run gh or glab and return stdout. A failed call raises."""
    return subprocess.run(
        argv, input=stdin, capture_output=True, text=True, check=True
    ).stdout


def choose_event(findings: list[Finding], *, own_pr: bool) -> str:
    """Pick the review verdict. A PR's author can only comment on it."""
    if own_pr:
        return "COMMENT"
    if any(f.severity in _REQUEST_CHANGES for f in findings):
        return "REQUEST_CHANGES"
    # Suggestions alone do not hold a PR back, matching /pr-review's table.
    if any(f.severity == "important" for f in findings):
        return "COMMENT"
    return "APPROVE"


def hunk_spans(patch: str) -> list[tuple[int, int]]:
    """New-side line ranges a review comment may anchor to."""
    spans = []
    for match in _HUNK.finditer(patch or ""):
        start, count = int(match.group(1)), int(match.group(2) or 1)
        if count:  # "+N,0" is a pure deletion with no new-side line
            spans.append((start, start + count - 1))
    return spans


def _in_diff(spans: Spans, finding: Finding) -> bool:
    return finding.line is not None and any(
        a <= finding.line <= b for a, b in spans.get(finding.path, [])
    )


def _location(finding: Finding) -> str:
    return finding.path if finding.line is None else f"{finding.path}:{finding.line}"


def _with_outside(summary: str, outside: list[Finding]) -> str:
    """Append findings for files the PR does not touch, which have no thread."""
    if not outside:
        return summary
    parts = [summary.rstrip(), "", "### Findings outside the changed files", ""]
    for finding in outside:
        label = f"`{_location(finding)}` {finding.id} ({finding.severity})"
        parts += [label, "", finding.text(), ""]
    return "\n".join(parts).rstrip() + "\n"


def _overlaps(
    findings: list[Finding], threads: dict[tuple[str, int], tuple[str, str]]
) -> list[dict[str, str]]:
    """Return the findings that land on a line an unresolved thread covers."""
    hits = []
    for finding in findings:
        if finding.line is None:
            continue
        thread = threads.get((finding.path, finding.line))
        if thread:
            hits.append(
                {"finding": finding.id, "thread": thread[0], "author": thread[1]}
            )
    return hits


def _graphql(run: Runner, query: str, **variables: Any) -> dict[str, Any]:
    out = run(
        ["gh", "api", "graphql", "--input", "-"],
        json.dumps({"query": query, "variables": variables}),
    )
    response: dict[str, Any] = json.loads(out)
    if response.get("errors"):
        raise RuntimeError(json.dumps(response["errors"])[:500])
    return response["data"]


_PR_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      id headRefOid state author { login }
      reviews(states: PENDING, first: 20) {
        nodes { id author { login } comments { totalCount } }
      }
      reviewThreads(first: 100) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved path line
                comments(first: 1) { nodes { author { login } } } }
      }
    }
  }
}"""
# GitHub caps a connection at 100 nodes a page, so a PR with more threads
# than that is read the rest of the way by cursor.
_THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $after: String!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved path line
                comments(first: 1) { nodes { author { login } } } }
      }
    }
  }
}"""
_ADD_REVIEW = """
mutation($pr: ID!, $commit: GitObjectID) {
  addPullRequestReview(input: {pullRequestId: $pr, commitOID: $commit}) {
    pullRequestReview { id }
  }
}"""
_ADD_THREAD = """
mutation($pullRequestReviewId: ID!, $path: String!, $body: String!,
         $subjectType: PullRequestReviewThreadSubjectType,
         $line: Int, $side: DiffSide) {
  addPullRequestReviewThread(input: {pullRequestReviewId: $pullRequestReviewId,
    path: $path, body: $body, subjectType: $subjectType, line: $line,
    side: $side}) { thread { id } }
}"""
_SUBMIT = """
mutation($pullRequestReviewId: ID!, $event: PullRequestReviewEvent!,
         $body: String) {
  submitPullRequestReview(input: {pullRequestReviewId: $pullRequestReviewId,
    event: $event, body: $body}) { pullRequestReview { url state } }
}"""


def _all_review_threads(
    run: Runner, *, owner: str, name: str, pr: int, first: dict[str, Any]
) -> list[dict[str, Any]]:
    """Every review thread on the PR, from the first page onward."""
    page, threads = first, list(first["nodes"])
    while page["pageInfo"]["hasNextPage"]:
        data = _graphql(
            run,
            _THREADS_QUERY,
            owner=owner,
            name=name,
            number=pr,
            after=page["pageInfo"]["endCursor"],
        )
        page = data["repository"]["pullRequest"]["reviewThreads"]
        threads.extend(page["nodes"])
    return threads


def post_github(
    run: Runner,
    *,
    repo: str,
    pr: int,
    request: ReviewRequest,
) -> dict[str, Any]:
    """Post the request's findings as one submitted GitHub review."""
    findings, summary, pending = request.findings, request.summary, request.pending
    owner, name = repo.split("/", 1)
    viewer = run(["gh", "api", "user", "--jq", ".login"]).strip()
    data = _graphql(run, _PR_QUERY, owner=owner, name=name, number=pr)
    pull = data["repository"]["pullRequest"]
    if pull["state"] != "OPEN":
        return {"status": "not-open", "state": pull["state"]}
    mine = [r for r in pull["reviews"]["nodes"] if r["author"]["login"] == viewer]
    if mine and pending != "join":
        return {
            "status": "pending-draft",
            "review_id": mine[0]["id"],
            "draft_comments": mine[0]["comments"]["totalCount"],
        }
    if request.overlap != "post":
        open_threads = {
            (t["path"], t["line"]): (
                t["id"],
                t["comments"]["nodes"][0]["author"]["login"],
            )
            for t in _all_review_threads(
                run, owner=owner, name=name, pr=pr, first=pull["reviewThreads"]
            )
            if not t["isResolved"] and t["line"] is not None
        }
        hits = _overlaps(findings, open_threads)
        if hits:
            return {"status": "overlap", "overlaps": hits}

    files = json.loads(
        run(["gh", "api", f"repos/{repo}/pulls/{pr}/files", "--paginate", "--slurp"])
    )
    pages = files if files and isinstance(files[0], list) else [files]
    spans: Spans = {
        f["filename"]: hunk_spans(f.get("patch", "")) for p in pages for f in p
    }

    if mine:
        review_id = mine[0]["id"]
    else:
        added = _graphql(run, _ADD_REVIEW, pr=pull["id"], commit=pull["headRefOid"])
        review_id = added["addPullRequestReview"]["pullRequestReview"]["id"]

    outside = []
    for finding in findings:
        if finding.path not in spans:
            outside.append(finding)
            continue
        thread: dict[str, Any] = {
            "pullRequestReviewId": review_id,
            "path": finding.path,
            "body": finding.text(),
        }
        if _in_diff(spans, finding):
            thread.update(subjectType="LINE", line=finding.line, side="RIGHT")
        else:
            thread["subjectType"] = "FILE"
            if finding.line is not None:
                thread["body"] = (
                    f"_(line {finding.line}, outside the diff)_\n\n{thread['body']}"
                )
        _graphql(run, _ADD_THREAD, **thread)

    event = choose_event(findings, own_pr=pull["author"]["login"] == viewer)
    submitted = _graphql(
        run,
        _SUBMIT,
        pullRequestReviewId=review_id,
        event=event,
        body=_with_outside(summary, outside),
    )
    review = submitted["submitPullRequestReview"]["pullRequestReview"]
    return {"status": "submitted", "event": event, "url": review["url"]}


def _glab(
    run: Runner, method: str, path: str, body: dict[str, Any] | None = None
) -> Any:
    argv = ["glab", "api", path, "-X", method]
    if body is None:
        out = run(argv)
    else:
        argv += ["-H", "Content-Type: application/json", "--input", "-"]
        out = run(argv, json.dumps(body))
    return json.loads(out) if out.strip() else None


def _glab_pages(run: Runner, path: str) -> list[Any]:
    """GET every page of a GitLab list. A short page is the last one."""
    rows: list[Any] = []
    page = 1
    while True:
        batch = _glab(run, "GET", f"{path}?per_page={_GITLAB_PAGE}&page={page}")
        rows += batch or []
        if len(batch or []) < _GITLAB_PAGE:
            return rows
        page += 1


def post_gitlab(
    run: Runner,
    *,
    project: str,
    mr: int,
    request: ReviewRequest,
) -> dict[str, Any]:
    """Post the request's findings as draft notes, published as one review."""
    findings, summary, pending = request.findings, request.summary, request.pending
    base = f"projects/{quote(project, safe='')}/merge_requests/{mr}"
    viewer = _glab(run, "GET", "user")["username"]
    merge_request = _glab(run, "GET", base)
    if merge_request["state"] != "opened":
        return {"status": "not-open", "state": merge_request["state"]}
    drafts = _glab(run, "GET", f"{base}/draft_notes") or []
    if drafts and pending != "join":
        return {"status": "pending-draft", "draft_comments": len(drafts)}
    if request.overlap != "post":
        open_threads = {}
        for discussion in _glab_pages(run, f"{base}/discussions"):
            first = discussion["notes"][0]
            anchor = first.get("position") or {}
            if (
                first.get("resolvable")
                and not first.get("resolved")
                and anchor.get("new_line")
            ):
                key = (anchor["new_path"], anchor["new_line"])
                open_threads[key] = (discussion["id"], first["author"]["username"])
        hits = _overlaps(findings, open_threads)
        if hits:
            return {"status": "overlap", "overlaps": hits}

    version = _glab(run, "GET", f"{base}/versions")[0]
    diffs = _glab_pages(run, f"{base}/diffs")
    spans: Spans = {d["new_path"]: hunk_spans(d.get("diff", "")) for d in diffs}
    old_paths = {d["new_path"]: d.get("old_path", d["new_path"]) for d in diffs}

    outside = []
    for finding in findings:
        if finding.path not in spans:
            outside.append(finding)
            continue
        position: dict[str, Any] = {
            "base_sha": version["base_commit_sha"],
            "head_sha": version["head_commit_sha"],
            "start_sha": version["start_commit_sha"],
            "new_path": finding.path,
            "old_path": old_paths[finding.path],
        }
        note = finding.text()
        if _in_diff(spans, finding):
            position.update(position_type="text", new_line=finding.line)
        else:
            position["position_type"] = "file"
            if finding.line is not None:
                note = f"_(line {finding.line}, outside the diff)_\n\n{note}"
        _glab(run, "POST", f"{base}/draft_notes", {"note": note, "position": position})

    event = choose_event(findings, own_pr=merge_request["author"]["username"] == viewer)
    state = "requested_changes" if event == "REQUEST_CHANGES" else "reviewed"
    _glab(
        run,
        "POST",
        f"{base}/draft_notes/bulk_publish",
        {"note": _with_outside(summary, outside), "reviewer_state": state},
    )
    if event == "APPROVE":
        _glab(run, "POST", f"{base}/approve")
    return {
        "status": "submitted",
        "event": event,
        "url": merge_request.get("web_url", ""),
    }


def _load_findings(path: str) -> list[Finding]:
    with open(path, encoding="utf-8") as handle:
        items = json.load(handle)
    unknown = sorted(
        {
            str(item["severity"])
            for item in items
            if str(item["severity"]).lower() not in _SEVERITIES
        }
    )
    if unknown:
        raise ValueError(
            f"unknown severity {', '.join(unknown)}: use one of "
            "blocking, critical, important, suggestion"
        )
    return [
        Finding(
            id=str(item["id"]),
            severity=str(item["severity"]).lower(),
            path=str(item["path"]),
            line=None if item.get("line") is None else int(item["line"]),
            body=str(item["body"]),
        )
        for item in items
    ]


def main(argv: list[str] | None = None) -> int:
    """Post the review. Exit 3, 4 or 5 when the target needs a decision first."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--platform", choices=("github", "gitlab"), required=True)
    parser.add_argument("--repo", help="GitHub OWNER/REPO")
    parser.add_argument("--project", help="GitLab GROUP/PROJECT or numeric id")
    parser.add_argument("--pr", type=int, required=True, help="PR or MR number")
    parser.add_argument("--findings", required=True, help="JSON list of findings")
    parser.add_argument("--summary", help="Markdown file for the review body")
    parser.add_argument(
        "--pending",
        choices=("abort", "join"),
        default="abort",
        help="what to do with a pending draft review you already have",
    )
    parser.add_argument(
        "--overlap",
        choices=("abort", "post"),
        default="abort",
        help="what to do when a finding lands on a line with an unresolved thread",
    )
    args = parser.parse_args(argv)

    try:
        findings = _load_findings(args.findings)
    except ValueError as err:
        parser.error(str(err))
    summary = ""
    if args.summary:
        with open(args.summary, encoding="utf-8") as handle:
            summary = handle.read()

    request = ReviewRequest(
        findings=findings, summary=summary, pending=args.pending, overlap=args.overlap
    )
    try:
        result = _post(args, parser, request)
    except subprocess.CalledProcessError as err:
        # A failure after the review was opened leaves a pending draft; the
        # next run reports it as pending-draft and asks what to do.
        detail = (err.stderr or "").strip() or f"exit {err.returncode}"
        sys.stderr.write(
            f"{err.cmd[0]} failed: {detail}. A pending draft review may remain "
            "on the PR; rerun to see it, then join, submit or discard it.\n"
        )
        return 2
    return _report(result)


def _post(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    request: ReviewRequest,
) -> dict[str, Any]:
    """Send the review through the platform's CLI."""
    if args.platform == "github":
        if not args.repo:
            parser.error("--repo is required for github")
        return post_github(
            run_cli,
            repo=args.repo,
            pr=args.pr,
            request=request,
        )
    if not args.project:
        parser.error("--project is required for gitlab")
    return post_gitlab(
        run_cli,
        project=args.project,
        mr=args.pr,
        request=request,
    )


def _report(result: dict[str, Any]) -> int:
    """Print the outcome and return the exit code."""
    if result["status"] == "pending-draft":
        sys.stderr.write(
            f"You have a pending draft review with {result['draft_comments']} "
            "unsent comment(s) on this PR. Submitting would publish them too. "
            "Review them, then rerun with --pending join to add these findings "
            "and submit together, or submit or discard the draft first.\n"
        )
        print(json.dumps(result))
        return 3
    if result["status"] == "not-open":
        sys.stderr.write(
            f"The PR is {result['state'].lower()}; nothing was posted. A suggestion "
            "there cannot be applied: put the fix on a follow-up PR from the "
            "target branch.\n"
        )
        print(json.dumps(result))
        return 4
    if result["status"] == "overlap":
        sys.stderr.write(
            "These findings land on lines that already carry an unresolved "
            "thread. Read those threads: drop a duplicate, or reply there. "
            "Rerun with --overlap post to post anyway.\n"
        )
        print(json.dumps(result))
        return 5
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
