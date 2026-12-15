# Mc-incremental

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (`VexedPanda/Mc-incremental`). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root, created lazily. See `docs/agents/domain.md`.

## Working style

Use workflows and subagents for substantive work, to keep the main conversation's token usage low: delegate exploration, implementation, testing and reviews, and keep the main thread to orchestration and reporting.

## Adding features

Prefer an existing mod over custom code (KubeJS scripts, the Prestige mod) for a feature a mod already provides. Before adding either, research the candidate mods (NeoForge 1.21.1 support, maintenance, dependencies, client/server side, licence), recommend one, and ask the user before installing it.

## Pull requests

This is a vibe-coded project: merge PRs yourself as soon as they're pushed, without waiting for review. Open them ready for review (not draft) and squash-merge them into `main`.

## Pack layout

The packwiz pack lives in `pack/` (only its contents ship to players; docs, CI and agent files stay at the root). Work on it from inside `pack/`: `packwiz modrinth add <slug>`, `packwiz url add <name> <url>` for GitHub-hosted jars (e.g. the GTCEu snapshot and `mc-incremental-prestige` releases), then `packwiz refresh`. Prestige mod releases come from the mod repo's manual `Release` workflow. Release right away: as soon as a mod PR merges, dispatch the next minor version and update the Pack, without asking or batching (see the mod repo's `CLAUDE.md`). On a new version, re-run `packwiz url add "Mc-incremental Prestige" <new jar URL> --meta-name mcincremental-prestige` and refresh. CI fails if the index isn't refreshed, and exports a `.mrpack` artifact on every PR.

`scripts/smoke-test.sh` boots the Pack on a headless NeoForge server (about a minute) and fails unless the KubeJS assertions in `pack/kubejs/server_scripts/smoke_test.js` log `SMOKE-TEST RESULT: PASS` and ProjectE logs no EMC exploit worth 100+ EMC. It needs java 21, curl, python3 and flock. It covers the server side only: client-side behaviour such as EMI hiding (`pack/kubejs/client_scripts/`) is not tested. `scripts/check-client-defaults.sh` installs the Pack client-side and checks `options.txt` (runs in the Pack PR workflow). Add an assertion there for each configuration change, then `packwiz refresh`. The `Smoke test` workflow runs it on demand and nightly, not on PRs.

Runs are isolated, so several can run at once (e.g. one per worktree): each gets its own temp work dir by default (setting `SMOKE_WORK_DIR` overrides that, and that dir is wiped first, so never share one between runs; CI sets it because each job has its own runner) and a kernel-assigned free port, the shared download cache is locked, and each server JVM carries `-Dmcincremental.smoke.workdir=<its work dir>`. Only ever stop your own server by matching that marker; never kill other java processes.
