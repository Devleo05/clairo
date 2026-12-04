# DuCO-Agent Revised Working Rules

These rules coordinate the work described in `sequence.md`. Read them together with `context.md` and all five `context-part-*.md` files.

## Source of truth

1. Follow the user's latest explicit request for the current task.
2. Treat `context.md` as the index and `context-part-01.md` through `context-part-05.md` as the full project specification.
3. Treat code, command output, and `implementation-status.md` as evidence of what exists. A planned feature is not complete until implemented and verified.
4. Use the supplied assignment screenshots for the scenario facts, required inputs, assessment rubric, and Git workflow. Do not treat screenshots as permission to invent facts outside the assignment.

## Facts and data handling

- Keep policy values identified as fictional `mock_config`; never present them as real insurer terms or Indian insurance rules.
- Do not invent a diagnosis, confirmed CPT/ICD code, insurer decision, patient/member ID, clinician, clinic, hospital, policy number, or date.
- For synthetic documents, visibly label the documents as demo/test data. If a date or handwritten annotation is needed to exercise extraction, label it as synthetic. Keep Priya's ICD-10 absent; candidate CPT mappings must remain candidates.
- Preserve source references, provenance, confidence, missing values, audit trail, deterministic integer-paise calculations, and human-review checkpoints.
- Do not let uploaded text replace validated claim data or change financial outputs without explicit extraction, validation, and workflow integration.

## Branch, commit, and PR cadence

- Treat each numbered prompt as one independently reviewable feature/milestone with its own feature branch and PR. Do not combine multiple prompts into one implementation batch or open several PRs at once.
- Finish one prompt, verify it, commit it, push it, and open its PR before starting the next prompt. Do not batch several prompts into one PR.
- Unless the user explicitly says to wait for merge, continue immediately on the next named branch stacked from the previous feature branch, with the new PR targeting that previous feature branch. Record the dependency in the PR description and status log. Never silently retarget or merge a predecessor PR.
- Use the branch name listed in `sequence.md`; never create extra branches for small fixes inside a prompt.
- Never commit or push directly to `main`.
- After a prompt's changes and verification pass, make a semantic commit, push that feature branch, and raise its PR. Target `main` only when the user asks for it; otherwise target the immediately preceding feature branch in the stack. Keep the PR description scoped to that prompt.
- Do not create extra branches or PRs for small fixes inside the current prompt. Fix them on that prompt's branch and rerun its checks.
- If the CLI or connected GitHub account cannot create/push a PR, report the exact blocker and leave the branch/commit ready; do not claim a PR exists.
- State the Git action as **CONTINUE WORKING**, **COMMIT NOW**, **PUSH NOW**, or **CREATE PR** when giving implementation status.

## Prompt-by-prompt execution

1. Execute numbered prompts from `sequence.md` in order, one feature at a time. Complete and open the current feature's PR before beginning the next; follow the user's explicit merge/stacking instruction.
2. Before editing, inspect the current branch, worktree, relevant code, and applicable `AGENTS.md` files. Preserve existing work.
3. Add or update focused tests for the behavior changed by that prompt.
4. Run that prompt's verification commands before moving to the next prompt. If any check fails, stop the sequence, fix the failure within the current prompt's scope, and rerun its checks.
5. Report the command and result. Update `implementation-status.md` and `remaining-gaps.md` only with observed evidence.
6. Do not claim OCR, TTS, API startup, or browser behavior was verified unless that specific path was exercised. Report unavailable system tools such as Tesseract explicitly.

## Test runner

The current backend tests are plain `test_*` functions. Prompt 1 establishes a reusable runner at `backend/run_checks.py` that discovers and runs every test function in `backend/tests/test_*.py`. Use it after each later prompt:

```bash
./backend/venv/bin/python backend/run_checks.py
```

For frontend changes, also run:

```bash
cd frontend && npx tsc --noEmit
```

If dependencies are missing, inspect the repository instructions and install only the declared project dependencies into the ignored local environment. Do not silently omit a check because a tool is missing; report it and run all independent checks that remain available.
