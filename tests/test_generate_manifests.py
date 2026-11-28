import json
from pathlib import Path

import pytest

from generate_manifests import (
    Skill,
    build_copilot_marketplace,
    build_cursor_marketplace,
    build_marketplace,
    drifted_files,
    generated_files,
    parse_skill,
    read_skills,
    write_files,
)

CONFIG = {
    "name": "mkt",
    "description": "marketplace",
    "owner": {"name": "owner"},
    "homepage": "https://example.test",
    "category": "workflow",
    "bundle": {"name": "bundle", "description": "all"},
}
SKILLS = (Skill("alpha", "first"), Skill("beta", "second"))
README = "# title\n\nbefore\n\n<!-- skills:start -->\n<!-- skills:end -->\n\nafter\n"
USER_ONLY = "name: alpha\ndescription: first\ndisable-model-invocation: true"
IMPLICIT = "name: alpha\ndescription: first"
ALPHA_HOOKS = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "a"}]}]}
BETA_HOOKS = {
    "PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "b"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "c"}]}],
}


def write_skill(root: Path, dirname: str, frontmatter: str) -> None:
    skill_dir = root / "skills" / dirname
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n\n# body\n")


def write_codex_policy(root: Path, allow_implicit: bool) -> None:
    agents = root / "skills" / "alpha" / "agents"
    agents.mkdir(exist_ok=True)
    (agents / "openai.yaml").write_text(
        f"policy:\n  allow_implicit_invocation: {str(allow_implicit).lower()}\n"
    )


def write_repo(root: Path, config: dict = CONFIG, readme: str = README) -> None:
    write_skill(root, "alpha", IMPLICIT)
    write_skill(root, "beta", "name: beta\ndescription: second")
    scripts = root / "scripts"
    scripts.mkdir()
    (scripts / "marketplace.config.json").write_text(json.dumps(config))
    (root / "README.md").write_text(readme)


def catalog(root: Path, relative: str) -> dict:
    return json.loads(generated_files(root)[root / relative])


@pytest.mark.parametrize(
    ("frontmatter", "description"),
    [
        ("description: first", "first"),
        ("description: >\n  one\n  two", "one two"),
        (f"description: {'x' * 1024}", "x" * 1024),
    ],
)
def test_parse_skill_reads_description_as_one_line(frontmatter, description):
    skill = parse_skill(f"---\nname: {'a' * 64}\n{frontmatter}\n---\nbody")

    assert skill.description == description


@pytest.mark.parametrize(
    "text",
    [
        "# no frontmatter",
        "---\nname: alpha\n---\nbody",
        "---\nname: Alpha\ndescription: first\n---\nbody",
        "---\nname: al--pha\ndescription: first\n---\nbody",
        f"---\nname: {'a' * 65}\ndescription: first\n---\nbody",
        f"---\nname: alpha\ndescription: {'x' * 1025}\n---\nbody",
    ],
)
def test_parse_skill_rejects_invalid_frontmatter(text):
    with pytest.raises(ValueError):
        parse_skill(text)


def test_read_skills_sorts_by_name_and_loads_hooks(tmp_path):
    write_skill(tmp_path, "beta", "name: beta\ndescription: second")
    write_skill(tmp_path, "alpha", "name: alpha\ndescription: first")
    hooks_dir = tmp_path / "skills" / "alpha" / "hooks"
    hooks_dir.mkdir()
    (hooks_dir / "hooks.json").write_text(json.dumps({"hooks": ALPHA_HOOKS}))

    assert read_skills(tmp_path / "skills") == (Skill("alpha", "first", hooks=ALPHA_HOOKS), SKILLS[1])


@pytest.mark.parametrize(
    ("frontmatter", "allow_implicit"),
    [
        ("name: other\ndescription: first", None),
        (USER_ONLY, None),
        (USER_ONLY, True),
        (IMPLICIT, False),
    ],
    ids=["name-differs-from-directory", "user-only-without-policy", "user-only-but-implicit", "implicit-but-disabled"],
)
def test_read_skills_rejects_a_skill_that_disagrees_with_its_directory_or_codex_policy(
    tmp_path, frontmatter, allow_implicit
):
    write_skill(tmp_path, "alpha", frontmatter)
    if allow_implicit is not None:
        write_codex_policy(tmp_path, allow_implicit)

    with pytest.raises(ValueError):
        read_skills(tmp_path / "skills")


@pytest.mark.parametrize(
    ("frontmatter", "allow_implicit"),
    [(USER_ONLY, False), (IMPLICIT, True), (IMPLICIT, None)],
)
def test_read_skills_accepts_a_codex_policy_that_matches_the_frontmatter(
    tmp_path, frontmatter, allow_implicit
):
    write_skill(tmp_path, "alpha", frontmatter)
    if allow_implicit is not None:
        write_codex_policy(tmp_path, allow_implicit)

    assert read_skills(tmp_path / "skills")[0].name == "alpha"


def test_claude_marketplace_lists_each_skill_then_a_bundle_loaded_from_the_repo_root():
    plugins = build_marketplace(CONFIG, SKILLS)["plugins"]

    assert [(p["name"], p["skills"], p["description"]) for p in plugins] == [
        ("alpha", ["./skills/alpha"], "first"),
        ("beta", ["./skills/beta"], "second"),
        ("bundle", ["./skills/alpha", "./skills/beta"], "all"),
    ]
    assert {(p["source"], p["strict"]) for p in plugins} == {("./", False)}
    assert all("version" not in p and "hooks" not in p for p in plugins)


def test_skills_cli_last_matching_plugin_groups_every_skill_under_bundle():
    plugins = build_marketplace(CONFIG, SKILLS)["plugins"]
    groups = {path: plugin["name"] for plugin in plugins for path in plugin["skills"]}

    assert groups == {"./skills/alpha": "bundle", "./skills/beta": "bundle"}


def test_hooks_are_inlined_per_skill_merged_in_the_bundle_and_left_in_the_skill_for_cursor():
    hooked = (Skill("alpha", "first", hooks=ALPHA_HOOKS), Skill("beta", "second", hooks=BETA_HOOKS))

    claude = build_marketplace(CONFIG, hooked)["plugins"]
    copilot = build_copilot_marketplace(CONFIG, hooked)["plugins"]
    cursor = build_cursor_marketplace(CONFIG, hooked)["plugins"]

    assert claude[0]["hooks"] == ALPHA_HOOKS
    assert claude[-1]["hooks"] == {
        "PreToolUse": ALPHA_HOOKS["PreToolUse"] + BETA_HOOKS["PreToolUse"],
        "Stop": BETA_HOOKS["Stop"],
    }
    assert copilot[0]["hooks"] == ALPHA_HOOKS
    assert all("hooks" not in plugin for plugin in cursor)


def test_cursor_catalog_points_each_plugin_at_its_directory_and_versions_only_the_catalog(tmp_path):
    write_repo(tmp_path, {**CONFIG, "version": "1.2.3"})
    files = generated_files(tmp_path)
    plugins = json.loads(files[tmp_path / ".cursor-plugin" / "marketplace.json"])["plugins"]

    assert [(p["name"], p["source"]) for p in plugins] == [
        ("alpha", "./skills/alpha"),
        ("beta", "./skills/beta"),
        ("bundle", "./skills"),
    ]
    assert all("strict" not in p and p["version"] == "1.2.3" for p in plugins)
    assert plugins[-1]["skills"] == ["./alpha", "./beta"]
    for plugin in plugins:
        manifest = json.loads(files[tmp_path / plugin["source"] / ".cursor-plugin" / "plugin.json"])
        assert "version" not in manifest


def test_cursor_sources_have_manifests_and_discover_every_skill(tmp_path):
    write_repo(tmp_path)
    write_files(generated_files(tmp_path))
    marketplace = json.loads((tmp_path / ".cursor-plugin" / "marketplace.json").read_text())

    for plugin in marketplace["plugins"]:
        source = tmp_path / plugin["source"]
        manifest = json.loads((source / ".cursor-plugin" / "plugin.json").read_text())
        assert manifest["name"] == plugin["name"]
        assert manifest["description"] == plugin["description"]
        if plugin["name"] == "bundle":
            assert manifest["skills"] == ["./alpha", "./beta"]
            assert all((source / path / "SKILL.md").is_file() for path in manifest["skills"])
        else:
            assert "skills" not in manifest
            assert (source / "SKILL.md").is_file()


def test_copilot_catalog_selects_skills_from_the_repo_root(tmp_path):
    write_repo(tmp_path)
    marketplace = catalog(tmp_path, ".github/plugin/marketplace.json")

    assert marketplace["metadata"]["description"] == CONFIG["description"]
    assert [p["skills"] for p in marketplace["plugins"]] == [
        ["./skills/alpha"],
        ["./skills/beta"],
        ["./skills/alpha", "./skills/beta"],
    ]
    assert {(p["source"], p["strict"]) for p in marketplace["plugins"]} == {("./", False)}


def test_generated_files_cover_claude_cursor_copilot_and_readme(tmp_path):
    write_repo(tmp_path)

    assert set(generated_files(tmp_path)) == {
        tmp_path / ".claude-plugin" / "marketplace.json",
        tmp_path / ".cursor-plugin" / "marketplace.json",
        tmp_path / ".github" / "plugin" / "marketplace.json",
        tmp_path / "skills" / "alpha" / ".cursor-plugin" / "plugin.json",
        tmp_path / "skills" / "beta" / ".cursor-plugin" / "plugin.json",
        tmp_path / "skills" / ".cursor-plugin" / "plugin.json",
        tmp_path / "README.md",
    }


def test_drifted_files_reports_missing_and_stale_files_including_the_readme_index(tmp_path):
    write_repo(tmp_path)
    files = generated_files(tmp_path)
    assert drifted_files(files) == list(files)

    write_files(files)
    assert drifted_files(files) == []

    marketplace = tmp_path / ".claude-plugin" / "marketplace.json"
    readme = tmp_path / "README.md"
    marketplace.write_text("{}")
    readme.write_text(readme.read_text().replace("| `/alpha`", "| `/gone`"))
    assert set(drifted_files(generated_files(tmp_path))) == {marketplace, readme}


def test_readme_index_has_a_row_per_skill_with_its_first_sentence_and_invoker(tmp_path):
    write_repo(tmp_path)
    write_skill(tmp_path, "alpha", USER_ONLY.replace("first", "Does the first thing. Then more."))
    write_codex_policy(tmp_path, False)

    rows = [
        line
        for line in generated_files(tmp_path)[tmp_path / "README.md"].splitlines()
        if line.startswith("| `/")
    ]

    assert rows == [
        "| `/alpha` | user only | Does the first thing. |",
        "| `/beta` | user or model | second |",
    ]


def test_readme_text_outside_the_markers_is_untouched(tmp_path):
    write_repo(tmp_path)

    readme = generated_files(tmp_path)[tmp_path / "README.md"]

    assert readme.startswith("# title\n\nbefore\n\n<!-- skills:start -->\n")
    assert readme.endswith("<!-- skills:end -->\n\nafter\n")


@pytest.mark.parametrize(
    "text",
    [
        "no markers\n",
        "<!-- skills:start -->\nonly a start\n",
        "<!-- skills:end -->\n<!-- skills:start -->\n",
    ],
)
def test_a_readme_without_both_markers_in_order_is_an_error(tmp_path, text):
    write_repo(tmp_path, readme=text)

    with pytest.raises(ValueError):
        generated_files(tmp_path)
