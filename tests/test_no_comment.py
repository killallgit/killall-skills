import io
import json
import os
import subprocess
import sys
import time

import pytest

import no_comment
from no_comment import (
    DEFAULT_STYLES, Comment, edit_is_safe, edited_paths, find_comments, load_scope, review_repo, reviewer_model,
    python_docstrings, python_shape, read_hook_input, run_reviewer, survey, targets, touched_files,
)

PY = '''#!/usr/bin/env python3
# /// script
# dependencies = ["x"]
# ///
import os  # noqa: F401
x = 1  # the answer
# increment
y = x + 1
s = "# not a comment"
'''

DOCSTRINGS = (
    '"""Module summary."""\n'
    "import os\n"
    "\n"
    "def f(x):\n"
    '    """Return x.\n'
    "\n"
    '    More detail."""\n'
    "    return x\n"
    "\n"
    "class Empty:\n"
    '    """Only a docstring."""\n'
)


@pytest.mark.parametrize("path, source, expected", [
    ("a.py", PY, [Comment(6, "the answer"), Comment(7, "increment")]),
    ("a.py", DOCSTRINGS, [Comment(1, "Module summary."), Comment(5, "Return x.")]),
    ("a.py", "# /// note\nx = 1  # real\n", [Comment(1, "/// note"), Comment(2, "real")]),
    ("a.sh", "#!/bin/sh\n# build it\necho ${#arr} \"#fff\"\n", [Comment(2, "build it")]),
    ("a.rb", '# frozen_string_literal: true\nputs "Hello #{name}"\nx = 1 # nosec\n', []),
    ("a.ts", "const u = 'http://x.io'; // base url\n/* header\n   still comment // inside */\n// eslint-disable-next-line\nrun();\n",
     [Comment(1, "base url"), Comment(2, "header")]),
    ("a.ts", "/**\n * Increment x.\n * More.\n */\nrun();\n/*\n * eslint-disable\n */\n", [Comment(1, "Increment x.")]),
    ("a.ts", "const s = 'a // b'; // real\n", [Comment(1, "real")]),
    ("a.rs", "fn f<'a>(x: &'a str) -> &'a str { x } // keep\n", [Comment(1, "keep")]),
    ("a.tsx", "const a = <p>don't</p>; // note\n", [Comment(1, "note")]),
    ("a.tsx", "const a = <p>don't // really</p>;\n", []),
    ("a.tsx", "const s = 'a; // b'; const t = <p>don't</p>;\n", []),
    ("a.md", "# heading\n", []),
    ("protocol.go", "// Generated from schema by gen.py. Do not edit.\npackage x // note\n", []),
])
def test_find_comments(path, source, expected):
    assert find_comments(path, source) == expected


@pytest.mark.parametrize("path, source, expected", [
    ("a.yml", "run: |  # note\n  echo hi\n", [Comment(1, "note")]),
    ("a.yml", "run: |\n  echo hi\nnext: 1\n  # indented comment\n", [Comment(4, "indented comment")]),
    ("a.sh", "echo $((1 << x))\n# real comment\n", [Comment(2, "real comment")]),
    ("a.yml", "# before\nrun: |\n  # literal\nnext: 1\n# after\n", [Comment(1, "before"), Comment(5, "after")]),
    ("a.sh", "# before\ncat <<EOF\n# literal\nEOF\n# after\n", [Comment(1, "before"), Comment(5, "after")]),
])
def test_literal_blocks_end_where_they_end(path, source, expected):
    assert find_comments(path, source) == expected


@pytest.mark.parametrize("opener, body", [("run: |", "  "), ("run: >-", "  "), ("- |", "  "), ("- run: |+", "    ")])
def test_hash_lines_in_yaml_block_scalars_are_protected(opener, body):
    source = f"{opener}\n{body}echo hi\n{body}# script line\n{body}echo bye\n"

    assert find_comments("a.yml", source) == []
    assert not edit_is_safe("a.yml", source, source.replace(f"{body}# script line\n", ""), DEFAULT_STYLES)


@pytest.mark.parametrize("source", [
    "cat <<EOF\n# literal text\nEOF\n",
    "cat <<-EOF\n# literal text\n\tEOF\n",
    "cat <<'EOF'\n# literal text\nEOF\n",
])
def test_hash_lines_in_heredocs_are_protected(source):
    deleted = "".join(line for line in source.splitlines(True) if "# literal text" not in line)

    assert find_comments("a.sh", source) == []
    assert not edit_is_safe("a.sh", source, deleted, DEFAULT_STYLES)


def test_python_docstrings_survive_a_deeply_nested_file():
    source = "x = " + "+".join(["1"] * 20000) + "\n"

    assert python_docstrings(source) == []
    assert python_shape(source) is None
    assert edit_is_safe("a.py", source, source, DEFAULT_STYLES)


@pytest.mark.parametrize("path, old, new, safe", [
    ("a.py", 'def f(x):\n    """Return x."""\n    return x\n', "def f(x):\n    return x\n", True),
    ("a.py", 'def f(x):\n    """Return x."""\n    return x\n', 'def f(x):\n    """Return x."""\n    return 0\n', False),
    ("a.py", 'def f(x):\n    """Return x."""\n    return x\n', "def f(x:\n", False),
    ("a.sh", "echo a  # b\n# c\n\nls\n", "echo a\n\nls\n", True),
    ("a.sh", 'echo "Issue #5"  # report\n', 'echo "Issue #5"\n', True),
    ("a.sh", "run: |\n  echo hi\n\n# c\nnext: 1\n", "run: |\n  echo hi\nnext: 1\n", True),
    ("a.sh", "echo a  # b\nls\n", "echo b\nls\n", False),
    ("a.sh", "set -e\nrm -rf build\n# clean\ndeploy --prod\n", "set -e\n# clean\ndeploy --prod\n", False),
    ("a.sh", "set -e\nrm -rf build\n# clean\ndeploy --prod\n", "", False),
    ("a.sh", "set -e\nrm -rf build\n# clean\ndeploy --prod\n", "set -e\nrm -rf build\ndeploy --prod\nextra\n", False),
    ("a.sh", 'echo "build #1"\n', 'echo "build\n', False),
    ("a.sh", "echo ${#arr}\n", "echo ${\n", False),
    ("a.sh", "#!/bin/bash\nls\n", "ls\n", False),
    ("a.yml", "run: |\n  echo hi\n\n  echo bye\n", "run: |\n  echo hi\n  echo bye\n", False),
    ("a.ts", "/**\n * Inc.\n */\nrun(); // go\n", "run();\n", True),
    ("a.c", "int a; /* open\n more */\n", "int a;\n", True),
    ("a.ts", 'const u = "a // b"; // c\n', 'const u = "a // b";\n', True),
    ("a.rs", "fn f<'a>(x: &'a str) {} // why\n", "fn f<'a>(x: &'a str) {}\n", True),
    ("a.tsx", "const a = <p>don't</p>; // note\n", "const a = <p>don't</p>;\n", True),
    ("a.c", "int a; /* c */ b();\n", "int a;\n", False),
    ("a.c", "/* c */ foo();\n", "\n", False),
    ("a.c", "#include <a.h>\nint a;\n", "int a;\n", False),
    ("a.c", "int a;\n*p = 1;\n", "int a;\n", False),
    ("a.ts", "foo(a, b); // x\n", "foo(a,\n", False),
    ("a.ts", 'const u = "x //y";\n', 'const u = "x\n', False),
    ("a.js", 'const g = glob("src/*.ts");\nimportant();\n', 'const g = glob("src/*.ts");\n', False),
    ("a.js", "const s = 'a //b';\n", "const s = 'a\n", False),
    ("a.ts", "const s = 'a /* x';\nrun();\n", "const s = 'a /* x';\n", False),
    ("a.tsx", "const a = <p>don't</p>; // note\nrun();\n", "const a = <p>don\nrun();\n", False),
    ("a.tsx", "const u = 'a, //cdn.x.com/y'; <i>don't</i>\n", "const u = 'a,\n", False),
])
def test_edit_is_safe(path, old, new, safe):
    assert edit_is_safe(path, old, new, DEFAULT_STYLES) is safe


def transcript(tmp_path, model):
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps({"message": {"model": "<synthetic>"}}) + "\n"
                    + json.dumps({"message": {"model": model}}) + "\n"
                    + json.dumps({"type": "user"}) + "\n")
    return str(path)


def test_reviewer_differs_from_worker_unless_overridden(tmp_path, monkeypatch):
    monkeypatch.delenv("NO_COMMENT_MODEL", raising=False)

    assert reviewer_model(transcript(tmp_path, "claude-opus-5-5")) == "haiku"
    assert reviewer_model(transcript(tmp_path, "claude-haiku-5-5")) == "sonnet"
    assert reviewer_model(transcript(tmp_path, "haiku-sonnet-blend")) == "haiku"
    monkeypatch.setenv("NO_COMMENT_MODEL", "opus")
    assert reviewer_model("") == "opus"


def scope_in(tmp_path, config=None):
    (tmp_path / ".commentrc").write_text(json.dumps({} if config is None else config))
    return load_scope(str(tmp_path))


def test_commentrc_is_opt_in(tmp_path):
    assert load_scope(str(tmp_path)) is None
    (tmp_path / ".commentrc").write_text("")
    assert load_scope(str(tmp_path)).allows("a.py")


def test_default_scope_takes_known_extensions_and_skips_vendored_and_generated_paths(tmp_path):
    scope = scope_in(tmp_path)

    assert scope.allows("src/a.py") and scope.allows("a.ts")
    for rel in ("README.md", "node_modules/x/index.js", "web/dist/app.js", "web/app.min.js", "api/service_pb2.py"):
        assert not scope.allows(rel)


def test_include_and_exclude_globs(tmp_path):
    scope = scope_in(tmp_path, {"include": ["src", "**/lib"], "exclude": ["tests", "src/gen", "*.snap.py"]})

    assert scope.allows("src/deep/a.py") and scope.allows("pkg/lib/b.py")
    assert not scope.allows("docs/src/a.py") and not scope.allows("scripts/a.py")
    assert not scope.allows("pkg/a/tests/t.py") and not scope.allows("src/tests/t.py")
    assert not scope.allows("src/gen/a.py") and not scope.allows("deep/x.snap.py")
    assert not scope.allows("vendor/a.py")


def test_extensions_map_new_suffixes_to_a_style(tmp_path):
    scope = scope_in(tmp_path, {"extensions": {".vue": "slash"}})

    assert scope.allows("a.vue")
    assert find_comments("a.vue", "x // note\n", scope.styles) == [Comment(1, "note")]


@pytest.mark.parametrize("config", [
    [], {"extensions": []}, {"extensions": {".x": ["slash"]}}, {"extensions": {".lua": "dash"}},
    {"include": "src/**"}, {"exclude": [1]},
])
def test_wrong_config_raises_value_error(tmp_path, config):
    with pytest.raises(ValueError):
        scope_in(tmp_path, config)


def edit_event(name, **args):
    return json.dumps({"message": {"content": [{"type": "tool_use", "name": name, "input": args}]}})


def test_edited_paths_collects_edit_tools_only(tmp_path):
    log = tmp_path / "t.jsonl"
    log.write_text("\n".join([
        edit_event("Edit", file_path="/a/x.py"),
        edit_event("NotebookEdit", notebook_path="/c/z.ipynb"),
        edit_event("Read", file_path="/d/no.py"),
        "not json",
    ]))

    assert edited_paths(str(log)) == {"/a/x.py", "/c/z.ipynb"}
    assert edited_paths(str(tmp_path / "missing.jsonl")) == set()


def test_targets_group_session_dirty_files_and_edited_files_by_repo(tmp_path):
    base = tmp_path.resolve()
    for name in ("home", "sdk", "plain"):
        (base / name).mkdir()
    for name in ("home", "sdk"):
        subprocess.run(["git", "init", "-q", str(base / name)], check=True)
    (base / "home" / "dirty.py").write_text("x = 1\n")
    (base / "sdk" / "src").mkdir()
    for rel in ("sdk/src/edited.py", "sdk/..odd.py", "plain/loose.py"):
        (base / rel).write_text("x = 1\n")
    log = base / "t.jsonl"
    log.write_text("\n".join(
        edit_event("Edit", file_path=str(base / rel))
        for rel in ("sdk/src/edited.py", "sdk/..odd.py", "plain/loose.py", "sdk/src/gone.py")
    ))

    assert targets(str(base / "home"), str(log)) == {
        str(base / "home"): {"dirty.py"},
        str(base / "sdk"): {"src/edited.py", "..odd.py"},
    }


def test_touched_files_include_staged_files_before_the_first_commit_and_unquoted_names(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "staged.py").write_text("x = 1\n")
    (tmp_path / "café.py").write_text("x = 1\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "staged.py"], check=True)

    assert touched_files(str(tmp_path)) == ["café.py", "staged.py"]


def fake_claude(tmp_path, monkeypatch, mode):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "claude"
    script.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "mode = os.environ['FAKE_CLAUDE']\n"
        "if os.environ.get('FAKE_LOG'):\n"
        "    open(os.environ['FAKE_LOG'], 'a').write('x')\n"
        "lines = open('a.py', 'rb').read().decode().splitlines(True)\n"
        "if mode == 'trim':\n"
        "    lines = [l for l in lines if '# note' not in l]\n"
        "if mode == 'mangle':\n"
        "    lines = [l.replace('return x', 'return 0') for l in lines if '# note' not in l]\n"
        "if mode == 'mangle_fail':\n"
        "    open('a.py', 'w').write('def f(x):\\n    return 0\\n')\n"
        "    open('other.py', 'a').write('x = 2\\n')\n"
        "    sys.stderr.write('quota'); sys.exit(1)\n"
        "if mode == 'badbytes':\n"
        "    open('a.py', 'wb').write(b'\\xff\\xfe not utf8\\n')\n"
        "    sys.exit(0)\n"
        "if mode == 'truncate':\n"
        "    open('other.py', 'w').write('y\\n')\n"
        "if mode == 'stray':\n"
        "    open('other.py', 'a').write('x = 2\\n')\n"
        "if mode == 'create':\n"
        "    open('made.py', 'w').write('z = 1\\n')\n"
        "open('a.py', 'wb').write(''.join(lines).encode())\n"
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_CLAUDE", mode)


def repo_with_comment(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".commentrc").write_text("{}")
    (tmp_path / "a.py").write_text("def f(x):\n    # note\n    return x\n")
    (tmp_path / "other.py").write_text("y = 1\n")


def review(tmp_path, rels=("a.py",)):
    return review_repo(str(tmp_path), set(rels), "haiku", False, time.monotonic() + 60)


def test_review_trims_a_comment_and_does_not_re_review_unchanged_content(tmp_path, tmp_path_factory, monkeypatch):
    repo_with_comment(tmp_path)
    log = tmp_path_factory.mktemp("log") / "calls.log"
    monkeypatch.setenv("FAKE_LOG", str(log))
    fake_claude(tmp_path, monkeypatch, "trim")

    assert "removed 1 of 1 comments in 1 files" in review(tmp_path)
    assert (tmp_path / "a.py").read_text() == "def f(x):\n    return x\n"
    assert review(tmp_path) is None
    assert log.read_text() == "x"


def test_review_without_commentrc_does_nothing(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    (tmp_path / ".commentrc").unlink()
    fake_claude(tmp_path, monkeypatch, "trim")

    assert review(tmp_path) is None
    assert "# note" in (tmp_path / "a.py").read_text()


def test_files_with_pattern_characters_in_the_path_are_not_reviewed(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    (tmp_path / "b[1].py").write_text("x = 1  # one\n")
    fake_claude(tmp_path, monkeypatch, "trim")

    assert "in 1 files" in review(tmp_path, ("a.py", "b[1].py"))
    assert "# one" in (tmp_path / "b[1].py").read_text()


def test_unsafe_edit_is_restored_byte_for_byte_and_every_rejected_copy_is_kept(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    original = b"def f(x):\r\n    # note\r\n    return x\r\n"
    (tmp_path / "a.py").write_bytes(original)
    fake_claude(tmp_path, monkeypatch, "mangle")

    assert "reverted unsafe edit to a.py" in review(tmp_path)
    assert (tmp_path / "a.py").read_bytes() == original
    (rejected,) = (tmp_path / ".git" / "no-comment-rejected").glob("a.py.*")
    assert b"return 0" in rejected.read_bytes()

    (tmp_path / "a.py").write_text("def f(x):\n    # note two\n    return x\n")
    review(tmp_path)

    assert len(list((tmp_path / ".git" / "no-comment-rejected").glob("a.py.*"))) == 2


def test_rejected_bytes_survive_when_the_reviewer_writes_invalid_utf8(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    original = (tmp_path / "a.py").read_bytes()
    fake_claude(tmp_path, monkeypatch, "badbytes")

    assert "reverted unsafe edit to a.py" in review(tmp_path)
    assert (tmp_path / "a.py").read_bytes() == original
    (rejected,) = (tmp_path / ".git" / "no-comment-rejected").glob("a.py.*")
    assert rejected.read_bytes() == b"\xff\xfe not utf8\n"


@pytest.mark.parametrize("mode, committed", [("stray", False), ("stray", True), ("create", False)])
def test_files_the_reviewer_touched_outside_the_flagged_set_are_reverted(tmp_path, monkeypatch, mode, committed):
    repo_with_comment(tmp_path)
    if committed:
        subprocess.run(["git", "-C", str(tmp_path), "add", "other.py"], check=True)
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "i"], check=True
        )
    fake_claude(tmp_path, monkeypatch, mode)

    message = review(tmp_path)

    if mode == "create":
        assert "reverted reviewer edits to made.py" in message
        assert not (tmp_path / "made.py").exists()
    else:
        assert "reverted reviewer edits to other.py" in message
        assert (tmp_path / "other.py").read_text() == "y = 1\n"


def test_failing_reviewer_that_already_edited_files_is_rolled_back_and_retried_later(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    original = (tmp_path / "a.py").read_text()
    fake_claude(tmp_path, monkeypatch, "mangle_fail")

    message = review(tmp_path)

    assert "reviewer (haiku) failed: quota" in message
    assert "reverted unsafe edit to a.py" in message and "reverted reviewer edits to other.py" in message
    assert (tmp_path / "a.py").read_text() == original
    assert (tmp_path / "other.py").read_text() == "y = 1\n"
    assert review(tmp_path) is not None


def test_an_oversized_file_the_reviewer_truncates_is_neither_deleted_nor_overwritten(tmp_path, monkeypatch):
    repo_with_comment(tmp_path)
    (tmp_path / "other.py").write_text("y = 1\n" * 10)
    monkeypatch.setattr(no_comment, "SNAPSHOT_LIMIT", 20)
    fake_claude(tmp_path, monkeypatch, "truncate")

    assert "other.py" not in review(tmp_path)
    assert (tmp_path / "other.py").read_text() == "y\n"


def test_reviewer_may_edit_only_the_flagged_files(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kwargs: calls.append(args))
    (tmp_path / "sub").mkdir()

    run_reviewer(str(tmp_path), "haiku", "p", 5, ["a.py", "sub/with space.py"])

    args = calls[0]
    root = os.path.realpath(tmp_path)
    allowed = args[args.index("--allowedTools") + 1:args.index("--strict-mcp-config")]
    assert allowed == ["Read", f"Edit(/{root}/a.py)", f"Edit(/{root}/sub/with space.py)"]
    assert args[args.index("--permission-mode") + 1] == "dontAsk"
    assert args[args.index("--setting-sources") + 1] == ""


def test_survey_reports_styles_directories_generated_files_path_characters_and_config_errors(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for rel, text in {
        "src/a.py": "x = 1\n",
        "src/b.py": "x = 1\n",
        "tests/t.py": "x = 1\n",
        "web/c.vue": "<template/>\n",
        "api/pb.go": "// Code generated by x. DO NOT EDIT.\npackage a\n",
        "node_modules/m/i.js": "a();\n",
        "app/[id]/page.ts": "a();\n",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)

    report = survey(str(tmp_path))

    assert "  .py 3 python" in report
    assert "  .vue 1 unsupported" in report
    assert "  src 2" in report and "  tests 1" in report
    assert "node_modules" not in report.split("per top-level directory:")[1].split("generated")[0]
    assert "generated files skipped: 1" in report
    assert "files skipped for special characters in the path: 1" in report
    assert "  tests 1" in report.split("conventional directories present")[1]

    (tmp_path / ".commentrc").write_text(json.dumps({"extensions": {".vue": "slash"}}))
    assert "  .vue 1 slash" in survey(str(tmp_path))
    (tmp_path / ".commentrc").write_text(json.dumps({"include": "src"}))
    with pytest.raises(ValueError):
        survey(str(tmp_path))


@pytest.mark.parametrize("text, expected", [("\n", {}), ("nope", {}), ("[1]", {}), ('{"cwd": "/x"}', {"cwd": "/x"})])
def test_hook_input_tolerates_blank_and_invalid_stdin(monkeypatch, text, expected):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    assert read_hook_input() == expected
