"""FR-1: the inventory is the denominator of every activation rate.

If it miscounts, every rate is wrong, and if its hash ignores a
description edit, a comparison cannot see which items changed.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.activation.inventory import (
    build_inventory,
    library_hash,
    main,
    missing_from_listing,
)

from .conftest import write


def test_inventory_lists_each_routed_kind_and_skips_disabled(plugin_tree):
    items = build_inventory(plugin_tree)
    assert [(i.id, i.kind) for i in items] == [
        ("alpha:shell-check", "skill"),
        ("alpha:ship", "command"),
        ("beta:sweep", "workflow"),
    ]


def test_folded_yaml_description_is_whitespace_normalized(plugin_tree):
    skill = next(i for i in build_inventory(plugin_tree) if i.kind == "skill")
    assert skill.description == "Audit shell scripts for quoting bugs."


def test_workflow_text_joins_description_and_when_to_use(plugin_tree):
    flow = next(i for i in build_inventory(plugin_tree) if i.kind == "workflow")
    assert flow.description == (
        "Sweep every area in parallel - Run before a release. It's read-only."
    )


def test_description_edit_changes_library_hash(plugin_tree):
    before = library_hash(build_inventory(plugin_tree))
    write(
        plugin_tree / "plugins/alpha/commands/ship.md",
        "---\ndescription: Commit, push, and open a PR.\n---\n\n# Ship\n",
    )
    assert library_hash(build_inventory(plugin_tree)) != before


def test_body_edit_leaves_library_hash_unchanged(plugin_tree):
    before = library_hash(build_inventory(plugin_tree))
    write(
        plugin_tree / "plugins/alpha/commands/ship.md",
        "---\ndescription: Commit and push the current branch.\n---\n\n# Other\n",
    )
    assert library_hash(build_inventory(plugin_tree)) == before


def test_missing_from_listing_names_items_the_init_event_lacks(plugin_tree):
    items = build_inventory(plugin_tree)
    init = {"skills": ["alpha:shell-check", "beta:sweep"], "slash_commands": []}
    assert missing_from_listing(items, init) == ["alpha:ship"]


def test_shared_id_is_one_routing_target_showing_the_command(plugin_tree):
    write(
        plugin_tree / "plugins/alpha/skills/ship/SKILL.md",
        "---\nname: ship\ndescription: Skill text the listing hides.\n---\n",
    )
    items = [i for i in build_inventory(plugin_tree) if i.id == "alpha:ship"]
    assert len(items) == 1
    assert items[0].kind == "command"
    assert items[0].description == "Commit and push the current branch."
    assert items[0].shadowed == ("plugins/alpha/skills/ship/SKILL.md",)


def test_workflow_outranks_command_for_a_shared_id(plugin_tree):
    write(
        plugin_tree / "plugins/beta/commands/sweep.md",
        "---\ndescription: Command text.\n---\n",
    )
    (item,) = [i for i in build_inventory(plugin_tree) if i.id == "beta:sweep"]
    assert item.kind == "workflow"
    assert item.shadowed == ("plugins/beta/commands/sweep.md",)


def test_no_routing_id_in_the_repo_is_shared_by_two_files():
    """A shadowed file's description never reaches routing (#1055).

    The listing shows one description per id, so a skill that shares its
    id with a command or workflow is invisible to the model. Rename the
    hidden side instead of adding to this list.
    """
    root = Path(__file__).resolve().parents[2]
    shared = {i.id: i.shadowed for i in build_inventory(root) if i.shadowed}
    assert shared == {}


def test_disabled_file_does_not_shadow(plugin_tree):
    write(
        plugin_tree / "plugins/alpha/skills/hidden/SKILL.md",
        "---\nname: hidden\ndescription: Visible skill.\n---\n",
    )
    (item,) = [i for i in build_inventory(plugin_tree) if i.id == "alpha:hidden"]
    assert item.kind == "skill" and item.shadowed == ()


def test_a_workflow_without_when_to_use_routes_its_description_alone(tmp_path):
    write(
        tmp_path / "plugins/p/workflows/w.js",
        "export const meta = {\n  name: 'w',\n  description: 'Sweep areas',\n}\n",
    )
    (item,) = build_inventory(tmp_path)
    assert item.description == "Sweep areas"


def test_cli_prints_counts_and_the_library_hash(plugin_tree, capsys):
    assert main(["--root", str(plugin_tree)]) == 0
    out = capsys.readouterr().out
    assert "routing targets:" in out and "files shadowed" in out
    assert out.splitlines()[1].startswith("library_hash ")


def test_cli_json_lists_every_item_with_its_path(plugin_tree, capsys):
    assert main(["--root", str(plugin_tree), "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [r["id"] for r in listed] == [i.id for i in build_inventory(plugin_tree)]


def _pair_tree(root, *, invokes: bool):
    write(
        root / "plugins/p/commands/rev.md",
        "---\ndescription: Review the branch.\n---\n\n"
        + ("Invoke `Skill(p:rev-playbook)`.\n" if invokes else "Do it by hand.\n"),
    )
    write(
        root / "plugins/p/skills/rev-playbook/SKILL.md",
        "---\nname: rev-playbook\ndescription: Branch review method.\n---\n",
    )
    return {i.id: i for i in build_inventory(root)}


def test_a_command_and_the_playbook_it_invokes_are_one_answer(tmp_path):
    """The #1055 renames split one id into a command and the skill it loads.
    Routing to either reaches the same workflow.
    """
    by_id = _pair_tree(tmp_path, invokes=True)

    assert by_id["p:rev"].alias == "p:rev-playbook"
    assert by_id["p:rev-playbook"].alias == "p:rev"


def test_a_same_named_skill_the_command_does_not_invoke_stays_separate(tmp_path):
    by_id = _pair_tree(tmp_path, invokes=False)

    assert by_id["p:rev"].alias is None
    assert by_id["p:rev-playbook"].alias is None


def test_a_workflow_and_its_playbook_stay_separate(tmp_path):
    """A workflow runs only when the user asks for one, so a model that picks
    it for a vague prompt chose wrong, and pairing would score that a hit.
    """
    write(
        tmp_path / "plugins/p/workflows/rev.js",
        "export const meta = {\n  name: 'rev',\n  description: 'Fan out a review.',\n}\n"
        "// Invoke Skill(p:rev-playbook)\n",
    )
    write(
        tmp_path / "plugins/p/skills/rev-playbook/SKILL.md",
        "---\nname: rev-playbook\ndescription: Branch review method.\n---\n",
    )
    by_id = {i.id: i for i in build_inventory(tmp_path)}

    assert by_id["p:rev"].kind == "workflow"
    assert by_id["p:rev"].alias is None
    assert by_id["p:rev-playbook"].alias is None


def test_a_session_command_pairs_with_the_playbook_it_invokes(tmp_path):
    """GIVEN a split where the command took -session and the skill -playbook
    WHEN the inventory is built
    THEN the two are one answer, as tome:research-session and
    tome:research-playbook are
    """
    write(
        tmp_path / "plugins/p/commands/research-session.md",
        "---\ndescription: Run a research session.\n---\n\n"
        "Invoke `Skill(p:research-playbook)`.\n",
    )
    write(
        tmp_path / "plugins/p/skills/research-playbook/SKILL.md",
        "---\nname: research-playbook\ndescription: Research method.\n---\n",
    )
    by_id = {i.id: i for i in build_inventory(tmp_path)}

    assert by_id["p:research-session"].alias == "p:research-playbook"
    assert by_id["p:research-playbook"].alias == "p:research-session"
