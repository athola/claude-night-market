"""FR-3: the free per-commit proxy. It cannot say whether the model
activates a skill, only whether a description edit made two items
harder to tell apart for a lexical ranker.
"""

from __future__ import annotations

import json
from dataclasses import replace

from scripts.activation.inventory import Item
from scripts.activation.labels import Case
from scripts.activation.router import (
    K1,
    B,
    Router,
    check,
    evaluate,
    main,
    snapshot,
    tokenize,
)


def _item(name: str, description: str) -> Item:
    return Item(
        f"p:{name}",
        "skill",
        "p",
        name,
        description,
        f"plugins/p/skills/{name}/SKILL.md",
    )


def _pos(cid: str, prompt: str, target: str) -> Case:
    return Case(id=cid, type="positive", prompt=prompt, target=target, cluster=target)


ITEMS = [
    _item("shell-check", "Audit shell scripts for quoting bugs."),
    _item("commit-push", "Commit staged changes and push the branch."),
]
CASES = [
    _pos("a.p1", "check my shell scripts for quoting bugs", "p:shell-check"),
    _pos("b.p1", "commit and push my branch", "p:commit-push"),
]


def test_rank_puts_lexical_match_first_and_breaks_ties_by_id():
    router = Router(ITEMS)
    assert router.rank("quoting bugs")[0][0] == "p:shell-check"
    assert [i for i, _ in router.rank("nothing matches")] == [
        "p:commit-push",
        "p:shell-check",
    ]


def test_snapshot_is_byte_identical_across_runs():
    one = json.dumps(snapshot(ITEMS, CASES), sort_keys=True)
    two = json.dumps(snapshot(ITEMS, CASES), sort_keys=True)
    assert one == two


def test_metrics_on_a_clean_library():
    metrics = evaluate(Router(ITEMS), CASES)
    assert metrics["mrr"] == 1.0
    assert metrics["top1"] == 1.0
    assert metrics["collisions"] == {}


def test_absorbed_terms_create_a_new_collision_and_baseline_clears_it():
    base = snapshot(ITEMS, CASES)
    greedy = [
        ITEMS[0],
        _item(
            "commit-push",
            "Commit and push, or check my shell scripts for quoting bugs.",
        ),
    ]
    ok, messages = check(base, snapshot(greedy, CASES))
    assert not ok
    assert any("new collision a.p1" in m and "p:commit-push" in m for m in messages)
    ok_after, _ = check(snapshot(greedy, CASES), snapshot(greedy, CASES))
    assert ok_after


def test_mrr_drop_past_tolerance_fails_even_without_new_collision():
    base = snapshot(ITEMS, CASES)
    current = dict(base, mrr=base["mrr"] - 0.02)
    ok, messages = check(base, current)
    assert not ok
    assert any("MRR" in m for m in messages)


def test_collision_from_unchanged_descriptions_is_not_blamed_on_the_edit():
    base = snapshot(ITEMS, CASES)
    current = json.loads(json.dumps(base))
    current["cases"]["a.p1"]["top1"] = "p:commit-push"
    ok, messages = check(base, current)
    assert ok
    assert not any("new collision" in m for m in messages)


def test_neighbors_count_items_ranked_above_target():
    items = ITEMS + [_item("lint", "Lint shell scripts.")]
    cases = [_pos("a.p1", "lint shell scripts", "p:shell-check")]
    metrics = evaluate(Router(items), cases)
    assert metrics["neighbors"]["p:shell-check"][0] == "p:lint"
    assert len(metrics["neighbors"]["p:shell-check"]) == 2


def test_cli_check_refuses_without_a_baseline(suite, capsys):
    assert main(["check", "--root", str(suite)]) == 1
    assert "no baseline" in capsys.readouterr().err


def test_cli_baseline_then_check_passes_on_an_unchanged_tree(suite, capsys):
    assert main(["baseline", "--root", str(suite)]) == 0
    assert (suite / "evals/activation/router-baseline.json").exists()
    assert main(["check", "--root", str(suite)]) == 0
    assert "If the change is intended" not in capsys.readouterr().out


def test_cli_check_fails_and_says_how_to_accept_a_new_collision(suite, capsys):
    main(["baseline", "--root", str(suite)])
    # shell-check absorbs every term the alpha:ship prompts use.
    (suite / "plugins/alpha/skills/shell-check/SKILL.md").write_text(
        "---\nname: shell-check\ndescription: alpha ship task alpha ship task\n---\n"
    )
    capsys.readouterr()
    assert main(["check", "--root", str(suite)]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and "router baseline" in out


def test_cli_report_prints_rates_then_collision_pairs(suite, capsys):
    assert main(["report", "--root", str(suite)]) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("positives ") and " MRR " in first


def test_a_case_added_after_the_baseline_is_not_judged_against_it():
    items = [_item("a", "alpha words"), _item("b", "beta words")]
    old = [Case("c1", "positive", "alpha words", "p:a", None, "p:a")]
    base = snapshot(items, old)
    new = old + [Case("c2", "positive", "beta words", "p:b", None, "p:b")]
    ok, messages = check(base, snapshot(items, new))
    assert ok, messages
    assert not any("c2" in m for m in messages)


def test_cli_check_names_the_case_whose_target_no_longer_exists(suite, capsys):
    (suite / "plugins/alpha/commands/ship.md").unlink()
    assert main(["check", "--root", str(suite)]) == 1
    err = capsys.readouterr().err
    assert "alpha.ship.p0" in err and "alpha:ship" in err


def test_cli_baseline_refuses_labels_naming_a_missing_target(suite, capsys):
    (suite / "plugins/alpha/commands/ship.md").unlink()
    assert main(["baseline", "--root", str(suite)]) == 1
    assert not (suite / "evals/activation/router-baseline.json").exists()


def test_a_tied_target_ranks_the_same_whatever_its_id():
    """A prompt matching nothing ties every item; the id must not pick a winner."""
    first = evaluate(Router(ITEMS), [_pos("t.1", "nothing matches", "p:commit-push")])
    last = evaluate(Router(ITEMS), [_pos("t.2", "nothing matches", "p:shell-check")])
    assert first["mrr"] == last["mrr"] == 0.5
    assert first["top1"] == last["top1"] == 0.0


def test_a_target_outranked_only_by_its_alias_ranks_first():
    """The command that loads the target playbook is the same answer, so it
    does not push the target down or count as a collision.
    """
    command = replace(
        _item("rev", "Review the branch for bugs."),
        kind="command",
        alias="p:rev-playbook",
    )
    playbook = replace(_item("rev-playbook", "Method notes."), alias="p:rev")
    other = _item("ship", "Commit and push.")
    case = _pos("rev.p1", "review the branch for bugs", "p:rev-playbook")

    metrics = evaluate(Router([command, playbook, other]), [case])

    assert metrics["cases"]["rev.p1"]["rank"] == 1
    assert metrics["collisions"] == {}


def _reference_scores(router: Router, prompt: str) -> dict[str, float]:
    """The per-document BM25 loop the postings index replaced."""
    terms = tokenize(prompt)
    out = {}
    for item_id, doc, length in zip(router.ids, router.docs, router.lengths):
        score = 0.0
        for term in terms:
            tf = doc.get(term, 0)
            if tf:
                norm = K1 * (1 - B + B * length / router.avgdl)
                score += router.idf[term] * tf * (K1 + 1) / (tf + norm)
        out[item_id] = score
    return out


def test_postings_scores_equal_the_per_document_loop_exactly() -> None:
    router = Router(
        [
            _item("alpha", "review review the code diff"),
            _item("beta", "write a commit message for staged changes"),
            _item("gamma", "review pull request comments"),
        ]
    )
    for prompt in ("review the diff review", "commit staged", "nothing matches", ""):
        assert router.scores(prompt) == _reference_scores(router, prompt)
