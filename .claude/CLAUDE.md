# Repository conventions

## Pull requests

**The base branch for every pull request is `main`**, which is also the repository's default
branch. `main` is protected: a PR merges only once its required CI checks are green.

Agents driving a PR follow `.claude/skills/steward/SKILL.md`: a `risk:` label, a stop after three
failed fix rounds, `factory:blocked` for spec questions, one item per PR. Once CI is
green, the `evaluator` skill checks the spec's `evaluator` rows in the running app.
Hidden acceptance tests live in the private `holdout` repo, written by the `test-writer` skill in a
session that never works on the implementation; the Holdout acceptance job runs them on PRs that say
`Spec: <slug>` and prints only `AC-n pass|fail` (docs-only PRs skip it). Never attach `holdout` to an implementing session.
If CI goes red on `main` after a merge, the Main guard workflow opens a `Revert <sha>` PR (or an issue);
merge it, or close it when a fix is already on the way.
To run a feature through all of this, start a cloud session and type `/factory <feature>`: the
`factory` skill starts one session per stage, tracks them and updates the Factory Board; `/factory`
alone shows where each feature stands.
Every Monday a scheduled task runs the `retro` skill: it logs the week's failures in
`docs/FACTORY_RETRO_LOG.md` and opens a `Factory retro <date>` PR with at most three rule changes.

Branch off `main` when starting work. If a branch was created from anything else, merge
`origin/main` into it before opening the PR so the diff shows only the intended change.

## Plugins

`.claude/settings.json` declares seven marketplaces and enables a plugin from each. Neither
entry does any fetching: `extraKnownMarketplaces` only *declares* a marketplace, and
`enabledPlugins` only flips a plugin on once it is installed. So each collaborator has to
register every marketplace and run every install once themselves:

```
claude plugin marketplace add DietrichGebert/ponytail
claude plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
claude plugin marketplace add pbakaus/impeccable
claude plugin install ponytail@ponytail
claude plugin install ui-ux-pro-max@ui-ux-pro-max-skill
claude plugin install impeccable@impeccable
```

The `marketplace add` lines are the step that is easy to miss. Skip them and the install
fails with `Plugin "ponytail" not found in marketplace "ponytail"` — which reads as if the
plugin were missing, when really the marketplace was never cloned. `claude plugin marketplace
list` printing `No marketplaces configured` confirms that case.

A `SessionStart` hook (`.claude/hooks/install-plugins.sh`, wired up in `settings.json`) now
runs those commands for you. It is idempotent — it skips anything already installed and
prints nothing — and it always exits 0, so a failure never blocks session start. It exists
mainly for cloud sessions (claude.ai/code and the mobile **Code** tab), which get a fresh
container every time and cannot run `/plugin` at all. Running the commands by hand is still
fine, and still the faster path on a local machine.

Hooks load at session start, so start a new session after installing before expecting
ponytail to take effect. That applies to the hook too: it installs the plugins during startup,
after the plugin registry has already been read, so the skills it fetches become selectable in
the *following* session. For cloud sessions each new session is a fresh container, which means
the first one after a container boot pays the install and the skills are live from then on. To
have them ready in the very first session instead, run the same commands from the cloud
environment's setup script, which runs before the session starts.

- **ponytail** — "lazy senior dev mode". Its hooks run on `SessionStart`, `SubagentStart`
  and `UserPromptSubmit`, and require `node` on `PATH`.
- **ui-ux-pro-max** — UI/UX design intelligence (styles, palettes, typography, charts,
  per-stack guidelines). Skills only, no hooks; its scripts run on demand and need `python3`.
- **impeccable** — frontend design fluency: one skill with sub-commands (`/impeccable:impeccable
  polish`, `audit`, `critique`, …) plus anti-pattern detection. Its hooks run on `SessionStart`,
  `PostToolUse` (Edit/Write) and `Stop`.

`settings.json` also enables three more plugins, which the same hook installs. By hand:

```
claude plugin marketplace add ayghri/i-have-adhd
claude plugin marketplace add forrestchang/andrej-karpathy-skills
claude plugin marketplace add blader/humanizer
claude plugin install i-have-adhd@i-have-adhd
claude plugin install andrej-karpathy-skills@karpathy-skills
claude plugin install humanizer@humanizer
```

- **i-have-adhd** — ADHD-friendly output: next action first, numbered steps, no tangents.
  `/i-have-adhd`. Always-on here: `install-plugins.sh` creates `~/.claude/.i-have-adhd-always`
  every session, so the plugin's own `SessionStart` hook loads the full ruleset. Say "stop adhd
  mode" to turn it off for one session; delete the `touch` line in the hook to opt out for good.
- **andrej-karpathy-skills** — the `karpathy-guidelines` skill: think before coding, simplicity
  first, surgical changes, goal-driven execution. Skill only.
- **humanizer** — rewrites AI-sounding text so it reads naturally. `/humanizer:humanizer`.
  Skill only.

And one more, the same way:

```
claude plugin marketplace add obra/superpowers-marketplace
claude plugin install superpowers@superpowers-marketplace
```

- **superpowers** — development workflow skills: brainstorming, writing plans, TDD,
  systematic debugging, worktrees. Its `SessionStart` hook loads `using-superpowers`.

## Which plugin does what

superpowers and ponytail pull in opposite directions (process vs. minimalism), so each owns a
phase:

- **Planning → superpowers.** For non-trivial work use `superpowers:brainstorming`, then
  `superpowers:writing-plans`. Apply ponytail's ladder to the plan itself: cut tasks that
  don't need to exist before writing them down. Trivial changes skip planning.
  Every spec ends with an `## Acceptance` table in the format of
  `docs/superpowers/ACCEPTANCE_TEMPLATE.md`; run the `spec-critic` skill on it, then the owner
  approves it before implementation starts.
  Show the owner every spec or plan for approval as a claude.ai artifact (Artifact tool), never only as chat text or a file path.
- **Implementation → ponytail.** Smallest working diff; follow the plan's tasks, not more.
- **Frontend design → impeccable and ui-ux-pro-max**, as before. After a UI change, screenshot
  the affected page with Playwright and run `/impeccable:impeccable audit`.
- **Review → ponytail.** Review with `/ponytail:ponytail-review` (over-engineering) plus
  `/code-review` (correctness). Do not use `superpowers:requesting-code-review` or
  `superpowers:receiving-code-review`.
- **Finishing → no auto-merge.** `superpowers:finishing-a-development-branch` must open a PR
  against `main` (see above); never merge locally.

## Coding rules (on top of ponytail)

The gaps ponytail leaves from `karpathy-guidelines`. Where they clash, these win.

- Ambiguity that would change the result → ask one question first. Otherwise default and say so.
- Don't touch adjacent code, comments or formatting. Mention unrelated dead code, don't delete it.
- Remove imports/variables your own change made unused.
- Never delete or weaken an existing test to make it pass. List every test change in the PR
  description.

## Asking the owner (button mode)

The owner answers by tapping buttons, not by typing. Every question to the owner goes through the
`AskUserQuestion` tool, never as plain chat text:

- Yes/no and approvals (specs, plans, PRs, destructive steps): two options, `Approve` and
  `Not approved`. Put what each one triggers in its description.
- Choices between options: one button per option, recommended first, marked `(Recommended)`.
- The question must stand alone: say what was found and what is being decided, since earlier chat
  may be hidden while the buttons are open.
- A spec or plan is still shown as an artifact first; the buttons collect the verdict.
- Auto-merge, no tap, for `risk:low` and `risk:normal`: only the factory dispatcher merges
  (`merge_pull_request`, `merge_method: merge`, `expectedHeadSha` the head it read every gate on; if the
  head moved, it reads them again), also when the PR is behind `main`, once all of these hold on that head:
  1. no changed file is in the steward table's `risk:high` row or under `docs/superpowers/specs/`,
     whatever the label;
  2. every required check is green;
  3. hidden rows: the PR's `Spec:` and `Rows:` lines match the spec and slice the dispatcher started its
     builder for (its board card and that session's prompt are the record); if not, this gate fails.
     A `Rows:` line, if present, lists exactly the rows of one slice in the spec's `## Slices`.
     The PR owes that slice's rows, or with a `Spec:` line and no `Rows:` line all the spec's rows, or with
     no `Spec:` line none. If the rows it owes include `holdout` rows, the `Holdout acceptance` log has a
     result line for each of them and every result line ends in pass; if they include none and it has a
     `Spec:` line, the log shows the own-rows run for it printing `holdout rows: 0` or `holdout: nothing to
     run` (a skipped run does not count). A PR with
     `Refs #<n>` to a `Nightly Holdout failed` issue ran all 6 shards green, or, if the check skipped, its
     linked manual `holdout.yml` run on that head is green;
  4. each review its paths require is there for that head's code, posted by a session the dispatcher
     started for it (its events show the post), with no open blocking finding, no `factory:blocked`
     label and no review thread waiting on the PR's agent: `Code review (factory)`; `UI review (factory)`
     when it touches `frontend/src/**`; when the spec has `evaluator` rows, an `Acceptance matrix
     (evaluator)` with an `Evidence review (factory)` that says `Verdict: pass`;
  5. GitHub shows it mergeable, with no conflict; if it refuses the merge as out of date, the dispatcher
     asks the builder to merge `origin/main` in and reads the gates again once green.
  It then tells the owner one line: PR, title, risk label, short SHA, plus `main has failing hidden tests:
  issue #<n>` while a `Nightly Holdout failed` issue is open. If `main` goes red afterwards, the Main guard
  opens a revert PR. Any other PR is the owner's to merge on GitHub, unless a rule below covers it.
- `risk:high`: unchanged, the owner merges it on GitHub; no agent merges it.
- Agents never approve a PR and never lower a risk label.
- Holdout PR: the test-writer session merges its own PR in the holdout repo, no tap, once that PR's check
  is green (`merge_method: merge`, `expectedHeadSha` the head the check passed on), if its diff is only
  under `specs/<slug>/` or, for the regression move, only that folder moved or copied into `regression/`.
  Any other holdout PR is the owner's.
- Spec PR: the owner's `Approve` on a spec, tapped in the session that wrote it on a question that shows
  the spec and the PR's head SHA and whose `Approve` description says it also merges the PR, merges that
  PR if its diff is exactly that one spec file. Once the checks on its head are green and it is mergeable,
  that session merges it (`merge_method: merge`, `expectedHeadSha` the current head) without a second
  question, if the spec file differs from the asked SHA at most in its `Status:` line; else it asks again.
  Being behind `main` does not matter; if GitHub refuses the merge as out of date, merge `origin/main` in
  and merge once green. Keep one `send_later` check-in until it merges. A decision relayed by another
  session is not that tap. Other PRs follow the rules above.

## Checks

- Backend: `cd backend && ruff check . && python3 -m pytest tests/<file>`
- Frontend: `cd frontend && npm run lint && npx tsc -b && npm test`
- API contract: after changing a request or response model, run `cd backend && python scripts/export_openapi.py`
  then `cd frontend && npm run gen:api`, fix the type errors `tsc -b` reports, and commit both generated files.
  A new `request<T>()` against an endpoint with a response model gets a line in `frontend/src/api/contract.ts`.
- Browser flow (cloud session): `bash .claude/hooks/ensure-deps.sh postgres && bash backend/scripts/e2e_stack.sh up`,
  then `cd backend && ARP_E2E_URL=http://localhost:5173 ARP_CHROMIUM_PATH=$(ls -d /opt/pw-browsers/chromium-*/chrome-linux*/chrome | head -1) pytest -m e2e tests/e2e`;
  `e2e_stack.sh down` when done. CI runs it as the "E2E (browser)" job.
- Mutation check (do the tests catch bugs?): `cd backend && pip install mutmut==3.8.0 "pytest<9.2" && python scripts/mutation_check.py --base origin/main`
  (some tests need `ARP_TEST_POSTGRES_DSN`). CI runs it nightly and on `risk:high` PRs; surviving mutants are weak tests.
  Frontend: `python3 .github/scripts/mutation_frontend.py --base=origin/main` (Stryker via npx, `frontend/stryker.config.json`).
- Secret scan: CI's gitleaks job is not in the Stop hook, and its generic-api-key rule flags id-like
  test literals (`snapshot_id="auth_1"`, test timestamps). Mark a false positive the way `.gitleaksignore`
  says: `# gitleaks:allow` at the end of the flagged line, in the same push that adds the fixture.
- Golden set (real model): PRs touching `arp/extraction`, `arp/llm`, `arp/golden_set`, `arp/grounding.py` or model
  settings in `arp/config.py` run `arp golden-set run` in CI and fail if any case fails. PRs touching
  `arp/transition_barrier/{extraction,golden,fetching,rule_book}.py`, `arp/transition_barrier/data` or
  `tests/golden/transition_barrier` also run `arp transition-barrier golden`. Needs the
  `ARP_ANTHROPIC_API_KEY` repo secret; without it the check warns and passes.
- Dependencies install on demand: run `bash .claude/hooks/ensure-deps.sh backend` (or `frontend`,
  `postgres`) before running tests by hand. It takes about 1 s when already installed. `/install-deps`
  installs everything in the background.

The Stop hook (`.claude/hooks/check.sh`) runs these on the code you changed and blocks finishing
on failure; CI runs the full suites on `main`. On a PR it skips the jobs whose files the PR does not touch
(rules: `.github/scripts/ci_changes.py`).

## Codebase context

To find your way around the code, read in this order:

1. The wiki first: the OpenWiki search tool (`openwiki_search`), or read `openwiki/quickstart.md` if the
   tool is not loaded.
2. Then `graphify query "<question>"`, `graphify path "A" "B"` or `graphify explain "X"` before grepping.
   INFERRED edges are guesses: check the source. The graph is `main` as of last night; your own changes
   are not in it. The session hook downloads it into `graphify-out/` a few minutes into a new container.
3. Then `notes/`. Notes override the wiki where they conflict.
4. Then source files, only for detail the above doesn't give.

After a change that alters behaviour, say whether `openwiki/` needs an update. Never edit `openwiki/` by
hand: the weekly `/context-refresh` PR regenerates it. Only `openwiki/INSTRUCTIONS.md` is hand-written.

Atlas: https://claude.ai/artifact/HiK8Umom2NheYkkQFFjRau

The Atlas page shows the graph, the wiki, the notes and the graph report in one place, on a laptop or a
phone. `/context-refresh --atlas-only` republishes it daily, `/context-refresh` weekly with the wiki PR.

Add this to the cloud environment's setup script. The weekly scheduled `/context-refresh` needs it to update
the wiki: the OpenWiki MCP server starts before the session hook's background install, so without it the
`openwiki_*` tools never load in a fresh scheduled container. Otherwise it is optional and only has graphify
and OpenWiki ready in the first session:

```
pip install graphifyy==0.9.92 && npm i -g openwiki@0.7.2
```

**Open the repo in Obsidian** (laptop): run `bash scripts/vault.sh`, which downloads last night's graph
and exports it to `graphify-out/obsidian/`, then open the repo root as a vault. The wiki, the graph
export and `notes/` are all in it; `[[...]]` links in notes resolve against the repo root.

## Invoking skills

The `/` autocomplete menu is a terminal-only feature. In cloud sessions — claude.ai/code and
the mobile **Code** tab — the composer is a plain chat box with no picker, so type the skill
name (`/graphify`) and send it, or just describe what you want and let the description trigger
it. Plugin skills are namespaced: `/ponytail:ponytail-review`, `/ui-ux-pro-max:design`.

## Matt Pocock skills

Ten skills from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, upstream
`49dd158`; the last four `bbadaa6`) are copied into `.claude/skills/`, not installed as a plugin, so they can be edited
and don't duplicate superpowers. Local edit: `handoff` and `improve-codebase-architecture` save to
`docs/handoffs/` and `docs/architecture-reviews/` instead of `/tmp`, so cloud sessions keep them.
Keep that edit when re-copying from upstream.

- `domain-modeling` — maintain `GLOSSARY.md` and ADRs in `docs/adr/`.
- `research` — answer a question from primary sources, saved as a cited Markdown file.
- `codebase-design` — deep-module vocabulary; `/improve-codebase-architecture` builds on it.
- `handoff` — `/handoff` writes a handoff doc for the next session.
- `grilling` — the interview step of `/improve-codebase-architecture`, and in the factory spec stage
  after brainstorming. For planning, `superpowers:brainstorming` still owns the phase.
- `grill-with-docs` — `/grill-with-docs` by hand: `grilling` plus `domain-modeling` in one session.
- `spec-review` (upstream `code-review`, renamed so it does not shadow the built-in `/code-review`) —
  two parallel reviewers: Standards and Spec. The factory review stage runs it.
- `writing-for-agents` — how to write skills and CLAUDE.md; use it when editing either.
- `software-factory` (upstream beta) — factory design vocabulary and the five questions per task.

## Mods

Three mods live in `.claude/mods/`. The repo root is a plugin marketplace
(`.claude-plugin/marketplace.json`, name `arp-mods`), and `install-plugins.sh` installs the mods
from it like the plugins above, so they are live from the session after the one that installed
them. They are read straight from `.claude/mods/`: after editing one, run `/reload-plugins`. By hand:

```
claude plugin marketplace add .
claude plugin install runs-pane@arp-mods
claude plugin install test-guard@arp-mods
claude plugin install token-usage@arp-mods
```

Keep them out of `.claude/skills/`: a trusted workspace would load them from there a second time.

- `test-guard` — toast + status line when an edit under `backend/tests/` or `frontend/tests/`
  removes tests or asserts (counted by regex). Never blocks the edit.
- `runs-pane` — live pane of `arp runs list`, refreshed every 15 s; `/runs` refreshes now.
  Needs `ARP_POSTGRES_DSN` and the backend installed, else it shows the error.
- `token-usage` — status line after each turn: context fill, session cost, rate-limit use
  (`ctx 45k/200k (23%) · $1.23 · 5h 42%`). When the current pace would use up a limit before it
  resets, it adds `⚠ 5h out in ~40m` and shows a toast once per limit window: start fewer parallel
  sessions or jobs until it clears. There is no cap on agent PRs in flight; this warning replaces it.

Check one with `claude plugin validate .claude/mods/<mod>` and `claude plugin test .claude/mods/<mod>`.

# graphify
- **graphify** (`.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.
