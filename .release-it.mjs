import conventionalCommits from 'conventional-changelog-conventionalcommits';

const preset = await conventionalCommits();

export default {
  npm: false,
  git: {
    requireBranch: 'main',
    commitMessage: 'chore: release v${version}',
    tagName: 'v${version}',
    pushArgs: ['--atomic', '--follow-tags'],
  },
  github: {
    release: true,
    releaseName: 'v${version}',
  },
  plugins: {
    '@release-it/bumper': {
      in: 'scripts/marketplace.config.json',
      out: 'scripts/marketplace.config.json',
    },
    '@release-it/conventional-changelog': {
      preset: { name: 'conventionalcommits' },
      infile: 'CHANGELOG.md',
      // Even docs-only and non-conventional merges produce a patch release.
      whatBump: commits => preset.whatBump(commits) ?? { level: 2 },
    },
  },
  hooks: {
    'before:init': 'uv run --python 3.12 scripts/generate_manifests.py --check',
    'after:bump': [
      'uv run --python 3.12 scripts/generate_manifests.py',
      'uv run --python 3.12 scripts/generate_manifests.py --check',
    ],
  },
};
