# Auto-merge gates

Only the factory dispatcher merges a `risk:low` or `risk:normal` PR with no owner tap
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
opens a revert PR.
