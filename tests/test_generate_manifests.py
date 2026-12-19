import json
import shutil
from pathlib import Path

import pytest
import yaml

import generate_manifests

from generate_manifests import (
    Skill,
    build_copilot_marketplace,
    build_cursor_marketplace,
    build_marketplace,
    drifted_files,
    generated_files,
    main,
    obsolete_cursor_manifests,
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


def test_repository_catalogs_publish_only_retained_skills():
    root = Path(__file__).resolve().parents[1]
    expected = [
        "architectural-review", "catch-up", "clean-tree", "git-janitor",
        "independent-review", "kustomize", "lets-finish", "logseq", "rust-app", "self-improve", "wait-for-action",
    ]
    assert [skill.name for skill in read_skills(root / "skills")] == expected
    files = generated_files(root)
    for relative in (
        ".claude-plugin/marketplace.json",
        ".cursor-plugin/marketplace.json",
        ".github/plugin/marketplace.json",
    ):
        path = root / relative
        assert path.read_text() == files[path]
        plugins = json.loads(files[path])["plugins"]
        assert [plugin["name"] for plugin in plugins] == [*expected, "killall-skills"]
        prefix = "./" if relative.startswith(".cursor-plugin") else "./skills/"
        assert plugins[-1]["skills"] == [f"{prefix}{name}" for name in expected]
    bundle = root / "skills/.cursor-plugin/plugin.json"
    assert bundle.read_text() == files[bundle]
    assert json.loads(files[bundle])["skills"] == [f"./{name}" for name in expected]


def test_standalone_plugins_are_opt_in_and_only_in_claude_codex_catalog():
    plugin = {"name": "example-hook", "source": "./plugins/example-hook",
              "description": "Run an example script."}
    config = {**CONFIG, "version": "1.2.3", "plugins": [plugin]}
    entries = build_marketplace(config, SKILLS)["plugins"]
    assert entries[-2] == {**plugin, "version": "1.2.3"}
    assert entries[-1]["skills"] == ["./skills/alpha", "./skills/beta"]
    for build in (build_cursor_marketplace, build_copilot_marketplace):
        assert "example-hook" not in [p["name"] for p in build(config, SKILLS)["plugins"]]


def test_read_skills_sorts_by_name(tmp_path):
    write_skill(tmp_path, "beta", "name: beta\ndescription: second")
    write_skill(tmp_path, "alpha", IMPLICIT)

    assert read_skills(tmp_path / "skills") == SKILLS


def test_read_skills_rejects_a_name_that_disagrees_with_its_directory(tmp_path):
    write_skill(tmp_path, "alpha", "name: other\ndescription: first")

    with pytest.raises(ValueError):
        read_skills(tmp_path / "skills")


@pytest.mark.parametrize("existing", [None, True, False])
def test_codex_policy_is_derived_from_user_only_frontmatter(tmp_path, existing):
    write_repo(tmp_path)
    write_skill(tmp_path, "alpha", USER_ONLY)
    if existing is not None:
        write_codex_policy(tmp_path, existing)
    path = tmp_path / "skills/alpha/agents/openai.yaml"

    policy = yaml.safe_load(generated_files(tmp_path)[path])

    assert policy["policy"]["allow_implicit_invocation"] is False


def test_codex_policy_preserves_metadata_and_other_policy_fields(tmp_path):
    write_repo(tmp_path)
    write_codex_policy(tmp_path, False)
    path = tmp_path / "skills/alpha/agents/openai.yaml"
    path.write_text("interface:\n  display_name: Alpha\npolicy:\n  allow_implicit_invocation: false\n  custom: value\ndependencies:\n  tools: []\n")

    data = yaml.safe_load(generated_files(tmp_path)[path])

    assert data == {
        "interface": {"display_name": "Alpha"},
        "policy": {"allow_implicit_invocation": True, "custom": "value"},
        "dependencies": {"tools": []},
    }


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


def test_readme_index_marks_a_skill_hidden_from_users_as_model_only(tmp_path):
    write_repo(tmp_path)
    write_skill(tmp_path, "alpha", "name: alpha\ndescription: first\nuser-invocable: false")

    readme = generated_files(tmp_path)[tmp_path / "README.md"]

    assert "| `/alpha` | model only | first |" in readme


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


@pytest.mark.parametrize("change", ["delete", "rename"])
def test_check_detects_and_regeneration_removes_obsolete_cursor_manifests(tmp_path, monkeypatch, change):
    write_repo(tmp_path)
    write_files(generated_files(tmp_path))
    old = tmp_path / "skills/alpha"
    obsolete = old / ".cursor-plugin/plugin.json"
    keep = old / ".cursor-plugin/notes.txt"
    keep.write_text("Not generated")
    (old / "SKILL.md").unlink()
    if change == "rename":
        write_skill(tmp_path, "renamed", "name: renamed\ndescription: Renamed skill")
    monkeypatch.setattr(generate_manifests, "__file__", str(tmp_path / "scripts/generate_manifests.py"))

    assert obsolete_cursor_manifests(tmp_path, generated_files(tmp_path)) == [obsolete]
    assert main(["--check"]) == 1
    assert obsolete.exists()
    assert main([]) == 0
    assert not obsolete.exists()
    assert keep.read_text() == "Not generated"
    assert main(["--check"]) == 0


def test_obsolete_cleanup_preserves_unregistered_manifests(tmp_path):
    write_repo(tmp_path)
    write_files(generated_files(tmp_path))
    custom = tmp_path / "skills/custom/.cursor-plugin/plugin.json"
    custom.parent.mkdir(parents=True)
    custom.write_text('{"name": "custom", "description": "Handwritten"}')

    assert obsolete_cursor_manifests(tmp_path, generated_files(tmp_path)) == []
    assert custom.exists()


def test_obsolete_cleanup_rejects_modified_previously_generated_manifests(tmp_path):
    write_repo(tmp_path)
    write_files(generated_files(tmp_path))
    (tmp_path / "skills/alpha/SKILL.md").unlink()
    manifest = tmp_path / "skills/alpha/.cursor-plugin/plugin.json"
    manifest.write_text('{"name": "alpha", "description": "Handwritten replacement"}')

    with pytest.raises(ValueError):
        obsolete_cursor_manifests(tmp_path, generated_files(tmp_path))
    assert manifest.exists()


def test_obsolete_cleanup_rejects_symlinked_skill_directories(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    write_repo(root)
    write_files(generated_files(root))
    external = tmp_path / "external"
    external.mkdir()
    (external / ".cursor-plugin").mkdir()
    manifest = external / ".cursor-plugin/plugin.json"
    manifest.write_text('{"name": "alpha", "description": "first"}')
    shutil.rmtree(root / "skills/alpha")
    (root / "skills/alpha").symlink_to(external, target_is_directory=True)

    with pytest.raises(ValueError):
        obsolete_cursor_manifests(root, generated_files(root))
    assert manifest.exists()


def test_check_detects_codex_policy_drift_and_regeneration_repairs_it(tmp_path, monkeypatch):
    write_repo(tmp_path)
    write_skill(tmp_path, "alpha", USER_ONLY)
    write_codex_policy(tmp_path, True)
    monkeypatch.setattr(generate_manifests, "__file__", str(tmp_path / "scripts/generate_manifests.py"))

    assert main(["--check"]) == 1
    assert main([]) == 0
    assert main(["--check"]) == 0
    path = tmp_path / "skills/alpha/agents/openai.yaml"
    assert yaml.safe_load(path.read_text())["policy"]["allow_implicit_invocation"] is False
