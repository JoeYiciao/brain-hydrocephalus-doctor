## Agent skills

### Issue tracker

Issues and PRDs are tracked in this repository's GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

This repository uses the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

This is a single-context repository. See `docs/agents/domain.md`.

## Research workflow

Use this default flow for research-backed code changes:

1. Run `setup-matt-pocock-skills` once when any required file under `docs/agents/` is missing.
2. Run `research` first when the work depends on external evidence or current technical facts.
3. Run `grill-with-docs` to resolve the design and update domain terminology or ADRs. Use `grill-me` only for standalone planning that needs no project documentation.
4. Run `prototype` when algorithm feasibility, state behaviour, or UI direction is still uncertain.
5. Run `to-spec`.
6. Run `to-tickets` for work that needs more than one independently verifiable vertical slice.
7. Run `implement`; it owns TDD at the agreed seams, regular checks, the full test suite, `code-review`, and the commit. Use the feature branch's creation base as the review fixed point. After review findings are fixed, review the revised diff again.
8. Validate research results against a fixed case set before accepting the change.

Research validation is complete only when:

- Thin-slice and thick-slice cases are both covered when slice thickness can affect the result.
- Before/after outputs and measurements are recorded for the same cases.
- Ground-truth cases report appropriate metrics such as Dice and HD95.
- Results without ground truth are described as plausibility evidence, not anatomical accuracy.
