# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---", re.DOTALL)
HYPHEN_CASE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_NAME = 64
MAX_DESCRIPTION = 1024
README_START = "<!-- skills:start -->"
README_END = "<!-- skills:end -->"
FIRST_SENTENCE = re.compile(r"(.*?[.!?])(?:\s|$)")


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    user_only: bool = False
    model_only: bool = False


def parse_skill(text: str) -> Skill:
    match = FRONTMATTER.match(text)
    if match is None:
        raise ValueError("SKILL.md has no frontmatter")
    fields = yaml.safe_load(match.group(1)) or {}
    if not fields.get("name") or not fields.get("description"):
        raise ValueError("frontmatter needs name and description")
    name = fields["name"]
    description = " ".join(fields["description"].split())
    if not HYPHEN_CASE.fullmatch(name) or len(name) > MAX_NAME:
        raise ValueError(f"{name}: name must be hyphen-case, at most {MAX_NAME} characters")
    if len(description) > MAX_DESCRIPTION:
        raise ValueError(f"{name}: description is over {MAX_DESCRIPTION} characters")
    return Skill(
        name,
        description,
        user_only=bool(fields.get("disable-model-invocation")),
        model_only=fields.get("user-invocable") is False,
    )


def read_skills(skills_dir: Path) -> tuple[Skill, ...]:
    skills = []
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        skill = parse_skill(skill_md.read_text())
        if skill.name != skill_md.parent.name:
            raise ValueError(f"{skill_md.parent.name} declares name {skill.name}")
        skills.append(skill)
    return tuple(skills)


def skill_path(skill: Skill) -> str:
    return f"./skills/{skill.name}"


def build_entry(
    config: dict,
    name: str,
    description: str,
    paths: list[str],
) -> dict:
    entry = {
        "name": name,
        "source": "./",
        "description": description,
        "strict": False,
        "skills": paths,
        "category": config["category"],
        "homepage": config["homepage"],
    }
    optional = {"version": config.get("version")}
    return {**entry, **{key: value for key, value in optional.items() if value}}


def plugin_entries(config: dict, skills: tuple[Skill, ...]) -> list[dict]:
    bundle = build_entry(
        config,
        config["bundle"]["name"],
        config["bundle"]["description"],
        [skill_path(skill) for skill in skills],
    )
    singles = [
        build_entry(
            config, skill.name, skill.description, [skill_path(skill)]
        )
        for skill in skills
    ]
    return [*singles, bundle]


def build_marketplace(config: dict, skills: tuple[Skill, ...]) -> dict:
    entries = plugin_entries(config, skills)
    # Non-skill plugins have their own roots and remain opt-in, outside the bundle.
    extras = [
        {**plugin, **({"version": config["version"]} if config.get("version") else {})}
        for plugin in config.get("plugins", [])
    ]
    return {
        "$schema": "https://anthropic.com/claude-code/marketplace.schema.json",
        "name": config["name"],
        "description": config["description"],
        "owner": config["owner"],
        "plugins": [*entries[:-1], *extras, entries[-1]],
    }


def host_metadata(config: dict) -> dict:
    metadata = {"description": config["description"]}
    if version := config.get("version"):
        metadata["version"] = version
    return metadata


def host_owner(config: dict) -> dict:
    return {"name": config["owner"]["name"]}


def build_copilot_marketplace(config: dict, skills: tuple[Skill, ...]) -> dict:
    return {
        "name": config["name"],
        "owner": host_owner(config),
        "metadata": host_metadata(config),
        "plugins": plugin_entries(config, skills),
    }


def build_cursor_marketplace(config: dict, skills: tuple[Skill, ...]) -> dict:
    def entry(name: str, description: str, source: str) -> dict:
        plugin = {
            "name": name,
            "source": source,
            "description": description,
            "category": config["category"],
            "homepage": config["homepage"],
        }
        if version := config.get("version"):
            plugin["version"] = version
        return plugin

    singles = [
        entry(skill.name, skill.description, f"./skills/{skill.name}") for skill in skills
    ]
    bundle = entry(config["bundle"]["name"], config["bundle"]["description"], "./skills")
    bundle["skills"] = [f"./{skill.name}" for skill in skills]
    return {
        "name": config["name"],
        "owner": host_owner(config),
        "metadata": host_metadata(config),
        "plugins": [*singles, bundle],
    }


def invoked_by(skill: Skill) -> str:
    if skill.user_only:
        return "user only"
    return "model only" if skill.model_only else "user or model"


def skill_row(skill: Skill) -> str:
    first = FIRST_SENTENCE.match(skill.description)
    summary = (first.group(1) if first else skill.description).replace("|", "\\|")
    return f"| `/{skill.name}` | {invoked_by(skill)} | {summary} |"


def render_readme(readme: str, skills: tuple[Skill, ...]) -> str:
    start, end = readme.find(README_START), readme.find(README_END)
    if start == -1 or end < start:
        raise ValueError(f"README.md needs {README_START} before {README_END}")
    header = "| Skill | Invoked by | What it does |\n| --- | --- | --- |"
    rows = "\n".join(skill_row(skill) for skill in skills)
    return f"{readme[:start + len(README_START)]}\n{header}\n{rows}\n{readme[end:]}"


def render(data: dict) -> str:
    return json.dumps(data, indent=2) + "\n"


def generated_files(root: Path) -> dict[Path, str]:
    config = json.loads((root / "scripts" / "marketplace.config.json").read_text())
    skills = read_skills(root / "skills")
    cursor = build_cursor_marketplace(config, skills)
    files = {
        root / ".claude-plugin" / "marketplace.json": render(
            build_marketplace(config, skills)
        ),
        root / ".cursor-plugin" / "marketplace.json": render(cursor),
        root / ".github" / "plugin" / "marketplace.json": render(
            build_copilot_marketplace(config, skills)
        ),
        root / "README.md": render_readme((root / "README.md").read_text(), skills),
    }
    for plugin in cursor["plugins"]:
        manifest = {key: plugin[key] for key in ("name", "description", "skills") if key in plugin}
        files[root / plugin["source"] / ".cursor-plugin" / "plugin.json"] = render(manifest)
    for skill in skills:
        policy_path = root / "skills" / skill.name / "agents" / "openai.yaml"
        if policy_path.exists() or skill.user_only:
            metadata = yaml.safe_load(policy_path.read_text()) if policy_path.exists() else {}
            metadata = metadata or {}
            policy = metadata.get("policy") or {}
            metadata["policy"] = {**policy, "allow_implicit_invocation": not skill.user_only}
            files[policy_path] = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True)
    return files


def obsolete_cursor_manifests(root: Path, files: dict[Path, str]) -> list[Path]:
    catalog = root / ".cursor-plugin" / "marketplace.json"
    if not catalog.exists():
        return []
    obsolete = []
    # The previous catalog records which per-skill manifests the generator owned.
    for plugin in json.loads(catalog.read_text())["plugins"]:
        name = plugin["name"]
        if not HYPHEN_CASE.fullmatch(name) or plugin["source"] != f"./skills/{name}":
            continue
        path = root / "skills" / name / ".cursor-plugin" / "plugin.json"
        if path in files:
            continue
        if (not path.resolve().is_relative_to(root.resolve())
                or any(part.is_symlink() for part in (path, path.parent, path.parent.parent))):
            raise ValueError(f"refusing to remove symlinked obsolete manifest: {path}")
        if not path.exists():
            continue
        expected = {key: plugin[key] for key in ("name", "description")}
        if json.loads(path.read_text()) != expected:
            raise ValueError(f"refusing to remove modified obsolete manifest: {path}")
        obsolete.append(path)
    return sorted(obsolete)


def drifted_files(files: dict[Path, str]) -> list[Path]:
    return [
        path
        for path, content in files.items()
        if not path.exists() or path.read_text() != content
    ]


def write_files(files: dict[Path, str]) -> None:
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parent.parent
    files = generated_files(root)
    obsolete = obsolete_cursor_manifests(root, files)
    if "--check" not in argv:
        for path in obsolete:
            path.unlink()
        write_files(files)
        return 0
    drifted = [*drifted_files(files), *obsolete]
    for path in drifted:
        print(f"out of date: {path.relative_to(root)}", file=sys.stderr)
    return 1 if drifted else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
