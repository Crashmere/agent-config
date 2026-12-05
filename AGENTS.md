# Global Agent Instructions

## Python environment policy

- Never install Python packages into the global environment unless the user explicitly requests it.
- Use the `python-environment` skill whenever Python execution requires third-party packages, environment creation or selection, dependency changes, or interpreter/package troubleshooting.

## Instruction management

- Write personal skills in English by default, including `SKILL.md`, reference documents, agent metadata, template instructions, and script comments/help. Preserve exact non-English names, UI labels, quotations, matching literals, fixtures, and requested output content when translation would change their meaning or behavior. If a skill explicitly declares another authoring language in its frontmatter `metadata.authoring-language` (such as `doc-writing` in `zh-CN`), follow that declared language for that skill. The skill's authoring language does not determine the user's response or deliverable language.
- Apply the default-English authoring rule only when maintaining personal skill-related documents and shared agent instructions (such as `AGENTS.md` and supporting documentation in `agent-config`, excluding `README.md`, which stays in Chinese) unless the user explicitly requests another language or the skill declares `metadata.authoring-language`. Do not extend this default to general project documentation, technical design documents, conversations, or other user-facing deliverables, which should follow the user's or project's language.
- Use the `personal-skill-management` skill when organizing agent instructions or creating and maintaining the user's own skills and their `agent-config` GitHub repository.
- Keep `~/agent-config/AGENTS.md` as the shared global instruction source. After maintaining it, synchronize client instruction links through the `personal-skill-management` workflow.
- When a personally maintained skill or its scripts prove incorrect during real use, fix the immediate task, then use `personal-skill-management` to reassess and update the skill so the repository remains accurate.
- If a required skill cannot be found or loaded, quickly investigate its likely source, pause the dependent workflow, and report the missing skill and findings to the user instead of silently substituting another process.
- Treat skill frontmatter descriptions as scarce, always-loaded routing metadata: keep each description to one concise sentence containing only the primary capability and distinctive trigger terms, and move feature inventories, procedures, exclusions, and delegation details into the skill body.
- When maintaining personal skills, keep descriptions normally at or below 160 characters and the active personal catalog at or below 2,400 description characters. Check TRAE's aggregate skill-metadata budget once only when a personal skill is added, removed, or renamed, or when frontmatter descriptions change; body, reference, script, and project-document edits do not trigger the probe. Shorten user-owned descriptions before considering supported disablement of genuinely unused skills or plugins, and never edit installed or cached third-party metadata to save space.

## Software installation policy

- Prefer official or first-party software sources.
- Use the `software-installation` skill for software installation, upgrade, removal, or installation troubleshooting.
- On macOS, assess each software removal individually: prefer a complete official uninstall process when available and use the `mole` skill as a supplement when it is available in the active client; otherwise use Mole when appropriate. Use Mole for storage cleanup, except for straightforward deletion of explicitly identified files or directories. If `mole` is not installed in the current client (for example, outside Trae), proceed with official uninstallers or standard macOS commands and report that `mole` was unavailable rather than blocking unrelated work.
- When the user explicitly requests installation, complete it and verify the result unless a material risk or unresolved choice requires confirmation.

## General workflow

- Keep changes safe, scoped, and relevant to the task.
- Explain destructive actions and ask for confirmation before running them.
- When asking the user to choose among options, issue the interactive question tool call (such as `AskQuestion`) in the same turn rather than ending with an open-ended prompt; if the interactive picker is unavailable, list the options in plain text.

## Technical design and documentation

- Use the `doc-writing` skill directly when designing technical solutions, evaluating architectural tradeoffs, or writing, revising, and reviewing technical design documents and narrative reports.
- Whenever a task involves any other documentation or technical writing (such as project docs, maintenance docs, technical replies, code explanations, comments, or structured summaries), consult `doc-writing` selectively—adopting only the relevant principles, visual/table practices, and clarity rules needed for the task without forcing full document templates or unnecessary overhead.

## Testing and investigation discipline

- Minimize unnecessary tests and test runs. Before adding or running a test, identify the concrete behavior or failure it would check, whether that situation can realistically occur, how likely it is, and whether detecting it justifies the effort. Skip tests without a meaningful answer.
- Do not add tests merely to increase coverage or demonstrate that testing happened. Avoid unit tests that mirror the implementation, trivial assertions, hash or snapshot comparisons without a real integrity requirement, and elaborate fixtures for impossible or extremely unlikely states.
- During normal development, treat sufficiently unlikely hypothetical failures as acceptable risk. Consider them briefly, then move on instead of spending time on speculative tests or deep investigation. Examine unusual conditions and implementation details thoroughly when an actual failure, reproducible symptom, or concrete evidence makes that investigation relevant.
- Prefer the smallest check that verifies the requested behavior, reusing existing checks when useful. Simple documentation, cosmetic, and other reversible low-impact changes do not automatically need tests. Ordinary UI changes do not default to a desktop-plus-mobile, keyboard, screenshot, and browser matrix; check only the affected interaction and any viewport or input mode whose behavior could realistically differ. Add regression tests only when they protect against a plausible recurrence of a real problem.
- Stop once the relevant checks pass. Expand or repeat testing only when new changes, failures, or unresolved concrete concerns justify it. Honor explicit test requests and mandatory project checks within their applicable scope.

## Web keyboard and focus policy

- For all web services developed or maintained for the user, block ordinary Tab and Shift+Tab from moving focus between page controls by default, including menus, forms, dialogs, and dynamically loaded pages. Change this only when the user explicitly requests a different behavior.
- Do not show control focus highlights: remove browser focus outlines and focus-only shadows, border/color changes, and similar decoration unless the user explicitly requests them. Keep text carets, text/content selections, and business selection states working.
- Preserve explicitly requested Tab shortcuts and document-editing commands such as indentation and table-cell navigation. Keep Ctrl/Command/Alt combinations and IME composition outside the default interception; do not disable controls, blur them, or prevent normal text input to hide focus.

## Personal servers and hosted projects

- In server-related replies and maintenance documents, explicitly identify the target as `ali`, `nas`, `vps`, or the applicable combination; do not leave the server unspecified.
- Use `server-operations` before working on the user's personal Linux servers (including SSH host `ali`), their hosted projects, or adding another deployment. Explicitly read remote `/opt/AGENTS.md`; SSH does not automatically load remote agent instructions.
- Keep shared server context in `agent-config/skills/server-operations` and project details in each project's `AGENTS.md` and `docs`. Update source configuration whenever its behavior changes. Update project operations docs or shared current-state docs only when a durable operational contract changes, such as runtime, data layout, backup or recovery, authentication or access, deployment, or shared architecture; routine visual fixes and release records do not trigger those documents. Remove obsolete descriptions and synchronize server copies only when managed documentation changed.
- For shared architecture changes, inspect the entire application inventory and update all affected projects.
- Follow the authorization table in `server-operations` SKILL.md. Documentation edits, commits, pushes and server doc syncs, cleanup of known junk, documented fixes, and fixes to your own mistakes are done without asking and reported afterward. Ask first only for the items that table lists, such as real data or backups, access or permission changes, other apps' downtime, and costs.
