# Release checks

## Local setup

Run `npm run checks:install` from a trusted checkout with Git, Node, npm and
the Python version in `.python-version`. Set `UMALYTICS_CHECK_PYTHON` to the
matching Python executable if the default interpreter differs. For example,
in PowerShell with the Python launcher installed, use

```powershell
$env:UMALYTICS_CHECK_PYTHON = py -3.15 -c "import sys; print(sys.executable)"
npm run checks:install
```

Setup creates an isolated Python environment with the check dependencies in
`.cache/check-env`. If the current Node version differs from `.node-version`,
setup also installs the matching platform binary in `.cache/check-node`.
Run setup again when the pins change or when publishing from a new worktree.

Git shares the pre-push hook across linked worktrees. Setup preserves existing
hooks. If a custom hook is already in use, run `scripts/pre-push` via
`sh` with the same standard input, propagate its exit status, and give each
hook a fresh copy of the input. The hook checks updates to the remote
`refs/heads/master`, including pushes from a differently named local branch.
Tags, branch deletions and other branches skip this local release check.

## Checking changes

- `npm run check:push` checks HEAD. Pass `-- --staged` to check the index
  before committing or `-- <full-commit-id>` to check a particular revision.
- The runner uses a temporary checkout of the exact tree, runs `npm ci`,
  audits the index and reference manifest, then runs the compatibility,
  frontend and functional groups. A failure stops the push. Local edits,
  ignored simulator installs and existing build outputs stay separate.
- To isolate a failure, use `npm run check:release -- --group system` or
  replace `system` with `inputs`, `compatibility` or `frontend`. Individual
  groups use the current checkout and require their dependencies on PATH.
- Pull requests run the same portable groups on a clean Ubuntu runner.
  Windows packaging, native lifecycle tests and publication stay in the
  master release workflow.

## Installed simulator

After building the desktop package with the pinned simulator, run

```powershell
npm run check:release -- --group installed-worker --python .cache/proxy-venv/Scripts/python.exe
```

This group requires the packaged persistent worker and dashboard assets.
It verifies the profile, source revision, prepared mechanics and executable
digest before running the installed catalog tests. Rebuild from the revision
in `simulation/source-lock.json` if a local worker is out of date.
