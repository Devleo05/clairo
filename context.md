# DuCO-Agent Project Context — Index

The complete project context is split across the five files below. Read **all five parts in order** before changing the project. The parts preserve the original requirements and section numbering. Part 1's title, introductory metadata, and table-of-contents links were adapted for the split. Each part is under 500 lines.

| Part | Sections | Lines | File |
|---|---|---:|---|
| 1 | Project overview through Coordination of Benefits (§§1–9) | 413 | [context-part-01.md](context-part-01.md) |
| 2 | Mock insurer APIs through multi-agent architecture (§§10–12) | 292 | [context-part-02.md](context-part-02.md) |
| 3 | Agent state/workflow through output requirements (§§13–17) | 365 | [context-part-03.md](context-part-03.md) |
| 4 | Technical architecture through testing strategy (§§18–24) | 431 | [context-part-04.md](context-part-04.md) |
| 5 | Git rules, assessment rubric, assumptions, roadmap, acceptance criteria, agent instructions, and original assignment text (§§25–30, Appendix A) | 317 | [context-part-05.md](context-part-05.md) |

## How to use these files

- Together, `context-part-01.md` through `context-part-05.md` are the requirements source of truth. `context.md` is this navigation index.
- Keep requirements separate from actual implementation status. Use `implementation-status.md` for verified repository state.
- Preserve the original section numbers when citing requirements, and include the part filename when useful (for example, “§25, `context-part-05.md`”).
- Do not treat requirements or proposed architecture as evidence that a feature has been implemented.
- The source images supplied with the assignment show the Sen scenario, the four required input files, the grading rubric, and the Git workflow. Those requirements are preserved in §§1–5, §25, §26, and Appendix A across the parts.

## Core repository rules

- Repository name: `duco-agent-ai-assessment`; product name: DuCO-Agent.
- Work on feature branches. Never commit or push directly to `main`.
- Use semantic commits and the Pull Request workflow. The repository is private on GitHub Free; do not assume server-side branch protection.
- Do not invent insurance terms, medical diagnoses, patient/provider details, or extracted values. Clearly label fictional mock configuration and preserve unknowns.

## Start here

Read all five parts in order, then `implementation-status.md`, `README.md`, `remaining-gaps.md`, and `EXPLANATION.md`. Inspect the actual Git state and implementation before continuing work.
