# Decisions

Short records of choices that are not obvious from the code.

## 2026-10-01 — source lives in this public repo
The installers were already served from here and `install.sh` points at
this repo's releases. Keeping source alongside them means free CI minutes,
no cross-repo token, and one place to look. Internal session notes
(`CHANGELOG.md`, `HANDOVER.md`, `docs/internal/`) stay gitignored.

## 2026-10-01 — installers are built by a CI matrix, never cross-built
The engine is a PyInstaller freeze and only runs on the platform that
built it. `release.yml` builds on macOS arm64, Ubuntu x64 and Windows x64
and attaches everything to a draft release; publishing is a human click.
`electron-builder` runs with `--publish never` so a `GH_TOKEN` in the
environment can never make it upload on its own.

## 2026-10-01 — a missing platform build is reported by name
Both installers read `SHA256SUMS` before downloading and list the builds
that exist when theirs is absent. The previous "check your network" on a
404 sent a Linux user chasing DNS.

## 2026-10-01 — lock files are generated with peer deps enforced
The authoring machine has `legacy-peer-deps=true` in `~/.npmrc`, which
drops electron-builder's platform peers (squirrel-windows, dmg-license)
from the lock; `npm ci` on a default-configured runner then refuses it.
Regenerate with `npx npm@10.9 install --package-lock-only
--legacy-peer-deps=false` when `desktop/package.json` changes.

## 2026-10-21 — tests run in ci on three oses and a frozen engine must boot before any release builds
`release.yml` used to build installers from whatever tree carried the tag;
the 64-test suite only ever ran on the authoring machine. `test.yml` now
runs the engine tests on macOS, Ubuntu and Windows, builds the UI, checks
that `protocol.py` and `types.ts` name the same events, and boots a
PyInstaller freeze through its WebSocket. The release workflow calls it
first. Windows cannot block yet because the suite still has POSIX-only
paths; it runs with `continue-on-error` until it is green.

## 2026-12-11 — macOS CI and release builds pin macos-15
GitHub retired the macos-14 arm64 image, so macOS jobs are cancelled before
they start. They pin `macos-15` rather than `macos-latest`, which GitHub
moves to a new OS on its own schedule; a release build should change OS only
in a commit.

## 2026-12-11 — main keeps Smart routing; from 0.3.0 only CI and `!` commands come over
Decided by Raushan. Since #18 local models run inside Smart routing and #20's
daily cap governs spend, so 0.3.0's policy ladder and user-set budget are not
ported. The CI gate (#2) and `!` commands (#12) stand on their own. A `!`
command's output is never logged: the model gets at most 4,000 characters of
it and no log path to read.
A `!` command that leaves a job running (`npm run dev &`) returns once the
shell exits, after a one-second grace for output; the job keeps running.
Old `!` output is compacted like tool output, to its command, exit code
and last lines.
