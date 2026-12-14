# Changelog

## [9.1.0](https://github.com/killallgit/killall-skills/compare/v9.0.2...v9.1.0) (2026-12-14)

### Features

* add self-improve completion plugin ([#62](https://github.com/killallgit/killall-skills/issues/62)) ([37804c2](https://github.com/killallgit/killall-skills/commit/37804c2fb90b0e466c4e10f5970d4b72dd4b9074))

## [9.0.2](https://github.com/killallgit/killall-skills/compare/v9.0.1...v9.0.2) (2026-12-10)

### Bug Fixes

* **lets-finish:** avoid repeated optimization follow-up prompts ([#61](https://github.com/killallgit/killall-skills/issues/61)) ([4e2383c](https://github.com/killallgit/killall-skills/commit/4e2383c24e556ee47515f8fc0adfb37353e03c3f))

## [9.0.1](https://github.com/killallgit/killall-skills/compare/v9.0.0...v9.0.1) (2026-12-10)

### Bug Fixes

* **lets-finish:** gate completion on scope and publishing authority ([#60](https://github.com/killallgit/killall-skills/issues/60)) ([4e3f5de](https://github.com/killallgit/killall-skills/commit/4e3f5de072ce3757e0bc4b962b428ec105d2aaac))

## [9.0.0](https://github.com/killallgit/killall-skills/compare/v8.1.2...v9.0.0) (2026-12-10)

### ⚠ BREAKING CHANGES

* remove end-session, session-eject, restate, make-the-change-easy, parse-dont-validate, and setup-agents-md from skill catalogs. Use scripts/setup-agents-md.sh for project instruction setup and scripts/coding-agent.py for explicit canonical-rule injection.

  * fix: guard coding task and setup invocation boundaries

### Features

* streamline skills and add coding launcher ([#59](https://github.com/killallgit/killall-skills/issues/59)) ([0e15a32](https://github.com/killallgit/killall-skills/commit/0e15a323efd08921238240cc77b1791b26ba6541))

## [8.1.2](https://github.com/killallgit/killall-skills/compare/v8.1.1...v8.1.2) (2026-12-09)

### Bug Fixes

* align canonical coding rules ([08474ed](https://github.com/killallgit/killall-skills/commit/08474ede7eaad670e70d6853357116a81cc729ec))

## [8.1.1](https://github.com/killallgit/killall-skills/compare/v8.1.0...v8.1.1) (2026-12-08)

### Bug Fixes

* **setup-agents-md:** refresh managed block and tighten testing policy ([#58](https://github.com/killallgit/killall-skills/issues/58)) ([1bac7f3](https://github.com/killallgit/killall-skills/commit/1bac7f315d6fc8d65aa84549e599d08a89aeafc4))

## [8.1.0](https://github.com/killallgit/killall-skills/compare/v8.0.0...v8.1.0) (2026-12-05)

### Features

* **lets-finish:** add retrospective and automatic safe cleanup ([#57](https://github.com/killallgit/killall-skills/issues/57)) ([fdf3a3d](https://github.com/killallgit/killall-skills/commit/fdf3a3dd4503bc4db87301dc92c849d319a268dc))

## [8.0.0](https://github.com/killallgit/killall-skills/compare/v7.0.2...v8.0.0) (2026-12-05)

### ⚠ BREAKING CHANGES

* Removed the house-rules and smell-to-refactoring skills; smell-to-refactoring is merged into make-the-change-easy.

### Code Refactoring

* consolidate craft skills and tighten skill descriptions ([#56](https://github.com/killallgit/killall-skills/issues/56)) ([597bbd5](https://github.com/killallgit/killall-skills/commit/597bbd5970af5d1fd4b63195b1423b8b0dd59ec3))

## [7.0.2](https://github.com/killallgit/killall-skills/compare/v7.0.1...v7.0.2) (2026-12-03)

## [7.0.1](https://github.com/killallgit/killall-skills/compare/v7.0.0...v7.0.1) (2026-12-03)

## [7.0.0](https://github.com/killallgit/killall-skills/compare/v6.2.0...v7.0.0) (2026-12-03)

### ⚠ BREAKING CHANGES

* marketplace hook generation is retired; no current skill uses it. Manual task tag:* commands are replaced by automatic main releases and task release (workflow dispatch).

### Features

* add clean-tree checkout synchronization skill ([#55](https://github.com/killallgit/killall-skills/issues/55)) ([88eca6b](https://github.com/killallgit/killall-skills/commit/88eca6b891d3ae44ab2f9f3ef0a4ffa30e705c81))
* install shared agent instructions for Claude and Codex ([#54](https://github.com/killallgit/killall-skills/issues/54)) ([b0e7dda](https://github.com/killallgit/killall-skills/commit/b0e7ddaed2e3fe38e6fc157b13cc1c2f88cb0ea5))

### Bug Fixes

* harden skill installation and automate releases ([7a6e6cb](https://github.com/killallgit/killall-skills/commit/7a6e6cba1ff4412a1bc5aaafb53dd53815af63ca))

New releases are recorded here automatically by release-it. Releases through
v6.2.0 predate this changelog; see the repository's Git tags for that history.
