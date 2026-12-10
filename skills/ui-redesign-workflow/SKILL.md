---
name: ui-redesign-workflow
description: Redesign and refactor web product UI/UX end-to-end with dual-track audits, interactive HTML concept prototypes, decision interviews, and visual verification.
---

# UI Redesign Workflow

Guide web product UI/UX redesigns from baseline audit and divergent prototyping through full-stack refactoring, visual verification, and cross-session handoff.

## Boundaries and cross-skill routing

- **Scope**: General-purpose web product UI/UX redesign and experiential refactoring. Stops after local code changes, build/targeted tests, and dual-viewport functional plus visual screenshot verification.
- **Exclusions**: Do not activate for isolated bug fixes or minor copy tweaks unless the user explicitly scopes a module as `L1`. Do not execute production deployment unless separately instructed (delegate server releases to `server-operations` when applicable).
- **Cross-skill delegation**:
  - Use `generative_ui` for interactive HTML concept prototypes.
  - Use `yuyan-doc` only when the user explicitly stores the persistent redesign plan in Yuyan.
  - Consult `doc-writing` if the user asks for standalone architecture or technical design documents outside the working plan.

## Redesign tiers and anti-drift gate

Assign an explicit tier before auditing any module. Default to `L2` or `L3`; never silently collapse an `L2`/`L3` redesign into bug-fixing.

| Tier | Intent | Mandatory design bar |
|---|---|---|
| **L3 — Full Redesign** | Rethink mental models, layout topology, and interaction carriers | Must propose structurally different workflows/layouts and render interactive HTML prototypes |
| **L2 — Layout & Flow Overhaul** | Preserve core features while rebuilding hierarchy, density, and flow | Must reorganize layout/flow and render interactive HTML prototypes before coding |
| **L1 — Polish & Hardening** | Structure is already sound; fix defects and refine interaction craft | Baseline hygiene cleanup plus smoothness/responsive polish; prototypes optional |

**Anti-drift rule**: If an `L2`/`L3` proposal only patches broken CSS, z-index, hit targets, or edge-case bugs without upgrading visual hierarchy and interaction smoothness, stop and redesign before asking for approval.

## Mode A: Whole-product total-to-part planning

Use this mode when the user wants to redesign an entire multi-page product incrementally:

1. Survey existing views, modals, shared shells, and styles without modifying code.
2. Group UI surfaces into cohesive modules/categories, establish or verify global Design Tokens and shared invariants, and assign default tiers (`L1`/`L2`/`L3`) to each module.
3. Persist the backlog in a tracking document (local Markdown by default, or `yuyan-doc` if requested) using the plan template in [references/plan-and-handoff-templates.md](references/plan-and-handoff-templates.md).
4. Execute **at most 1–2 modules per session** to prevent context-compaction fatigue and late-stage drift toward minimal patches.

## Mode B: Single-module redesign cycle

Run these 6 stages in order for each target module:

### 1. Read-only dual-track audit

Inspect the module's source code and experience the running UI across desktop (`1440×900`, `1100×800`) and mobile (`390×844`) strictly read-only. Never mutate live production data during baseline auditing.

Split findings into two separate sections so defects never crowd out design thinking:
- **Part A — Baseline hygiene**: Broken layouts, z-index collisions, undefined CSS classes, sub-44px mobile hit targets, missing `Esc` or scroll-lock handling. Treat these as automatic table-stakes fixes during implementation; do not spend interview time debating them.
- **Part B — First-principles UX and aesthetic critique**: Core job-to-be-done friction, unnecessary modal/tab switching, visual noise, broken state continuity, and interaction smoothness gaps. Evaluate against [references/craft-and-motion-checklist.md](references/craft-and-motion-checklist.md).

### 2. Concept divergence and interactive HTML prototypes (L2/L3)

Before converging on implementation details:
1. Propose **2–3 genuinely distinct design concepts** (include at least one refined structural evolution and one bold paradigm shift in layout, workflow, or interaction carrier).
2. **Always render interactive HTML prototypes** for L2/L3 concepts via `generative_ui` (or standalone previewable HTML artifacts if `generative_ui` is unavailable) so the user can directly click, test transitions, and compare visual craft instead of judging abstract bullet points.

### 3. Decision alignment interview

After the user reviews the concepts, resolve remaining workflow, visual density, edge-case, and API/data boundaries **one question at a time** using `ask_question` with a `(Recommended)` option.
- Forbid pseudo-options such as "fix bug vs. leave bug broken".
- Keep questions focused on paradigm choice, information density, mobile ergonomics, and any backend/schema changes required to support smooth UX.

### 4. Full-stack implementation

- **No artificial frontend-only ceiling**: Refactor frontend components, CSS/tokens, backend endpoints, or data models whenever needed to achieve zero-friction, smooth interaction. Confirm breaking API or database schema changes during Stage 3 before editing.
- Keep UI modules cleanly separated instead of bloating monolithic view/style files.
- Respect project and global `AGENTS.md` rules (including web keyboard/focus policies and safety constraints).
- When implementing or polishing interactive transitions (sliding tabs, collapsible regions, mount/exit presence, status text swaps, rolling counters, inline undo bars, or cancellable JS animations), consult [references/motion-recipes.md](references/motion-recipes.md) and reuse the repository's existing CSS/token motion layer rather than introducing heavy animation libraries.

### 5. Dual-viewport functional and visual verification

1. Run typecheck, production build, and relevant targeted tests.
2. Verify interactive workflows (especially state mutations) in a **local or isolated test environment**—never run destructive or write E2E checks against live production data.
3. Capture desktop (`1440×900`, `1100×800`) and mobile (`390×844`) screenshots of key states via browser verification, then **open and inspect the screenshots yourself with `read_file`** against [references/craft-and-motion-checklist.md](references/craft-and-motion-checklist.md) before reporting completion. Console-clean DOM checks alone are insufficient.

### 6. Plan sync and fresh-session handoff prompt

1. Update the persistent tracking document with the completed module status, newly established Design Tokens or shared components, and the next queued module.
2. Whenever finishing a module in a multi-module roadmap (especially after 1–2 modules in one conversation), append a copy-ready **Session Handoff Prompt** in the user's conversation language using [references/plan-and-handoff-templates.md](references/plan-and-handoff-templates.md) so the user can start a fresh session with zero repeated explanation.

## References

- Read [references/craft-and-motion-checklist.md](references/craft-and-motion-checklist.md) during Stage 1 (UX critique), Stage 2 (prototype design), and Stage 5 (screenshot visual review).
- Read [references/motion-recipes.md](references/motion-recipes.md) during Stage 2 (when validating interactive motion feel in prototypes) and Stage 4 (when implementing zero-dependency React, Vue, or CSS/WAAPI interaction primitives).
- Read [references/plan-and-handoff-templates.md](references/plan-and-handoff-templates.md) when initializing a total-to-part plan (Mode A) or writing a fresh-session handoff prompt (Stage 6).
