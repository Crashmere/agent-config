# Repository workflow

Read this reference when a change requires repository documentation, validation, local client discovery, Git commits, or GitHub synchronization.

## Prepare and document

1. Inspect Git status, the current branch and remote, `AGENTS.md`, `README.md`, affected skills, and relevant local links. Pull with fast-forward only when the working tree is clean and the branch is behind its remote.
2. Update `README.md` when a skill is added, renamed, removed, or materially changes purpose. Keep the existing concise Chinese inventory, link each entry only to `./skills/<skill-name>/SKILL.md`, and do not list bundled references, scripts, tests, or metadata files.
3. Update nearby `AGENTS.md` wording only when a stable routing or safety boundary is required.

## Validate proportionately

1. Run `python3 scripts/audit-repo.py` (standard-library only) to check frontmatter validity, description metadata budget, `agents/openai.yaml`, `README.md` inventory alignment, broken local Markdown links, unindexed `references/*.md`, orphan directories under `skills/`, and client symlinks in one pass. Combine with `skill-creator`'s validator, focused script invocations, and `git diff --check` as needed.
2. Expand validation only for shared infrastructure, cross-skill behavior, high-risk changes, or when focused checks cannot establish confidence. Do not rerun unrelated end-to-end workflows by default.
3. Do not install missing dependencies, recreate unavailable environments, or change the repository solely for optional broad validation. Use an available focused check and disclose meaningful unverified areas.

## Check the shared skill-metadata budget

1. Run this section only when a personal skill is added, removed, or renamed, or when a frontmatter description changes. Do not run it for edits limited to skill bodies, references, scripts, agent instructions, or project documentation.
2. In one pass, measure every active personal frontmatter description, not only the edited files, then run `traecli debug prompt-input 'skill budget probe'` and inspect the rendered `### Available skills` catalog. Keep each description normally at or below 160 characters and their combined total at or below 2,400 characters; confirm the changed catalog entries are active. Do not repeat the probe after an unchanged successful result.
3. Use a fresh TUI session and inspect its newest `traex_core_skills::render` entry only when the standalone output indicates truncation or there is concrete reason to suspect the active session retained stale metadata. The standalone debug command does not write its result to `traecli-tui.log`.
4. If truncation remains, preserve distinctive routing terms while shortening user-owned descriptions again. Consider `[[skills.config]]` with `enabled = false` only for genuinely unused or redundant capabilities, using a `name` or absolute `path` selector supported by the installed TRAE version.
5. Never edit installed system skills, plugin caches, installer-managed skills, or other third-party metadata for budget relief. If all skills remain listed and useful third-party sources dominate the remaining fixed budget, retain those capabilities and report the measured constraint instead of optimizing for a warning-free catalog.

## Make the skill discoverable

1. After adding, renaming, or removing a skill, run `scripts/sync-skill-links.sh` from the skill directory. Its default mode reports missing, conflicting, and stale links without changing them.
2. Review the report, then run `scripts/sync-skill-links.sh --apply` to create missing links for the supported clients (add `--prune-stale` after reviewing stale links from renamed or removed skills). The script may create client `skills` directories, never overwrites an existing path, and only prunes stale symlinks pointing into this repository. Resolve conflicts explicitly.
3. Re-run report-only mode and verify that at least Trae and Codex resolve the repository-owned `SKILL.md`.

Antigravity App's global skill directory is `~/.gemini/config/skills/`, which
the sync script also manages. The App discovers `.agents/skills/` only within
the workspace ancestry up to its repository root; `~/.agents/skills/` alone
does not provide global discovery for projects elsewhere. Keep the repository
as the source of truth and link each personal skill into the App's global
directory. Confirm the loaded names through the App's **Customizations >
Installed** view or its `/` command menu. The App rereads skills before each
turn and refreshes the customization list when that view opens. When checking a different
Antigravity surface or version, verify its discovery paths against the
[official discovery documentation](https://antigravity.google/docs/customization-discovery/)
before changing links; legacy IDE paths can differ from the App's paths.

## Keep global instructions connected

1. After maintaining the repository-root `AGENTS.md`, run `scripts/sync-skill-links.sh --instructions-only` and then `scripts/sync-skill-links.sh --instructions-only --apply` to create missing instruction links. These links point Trae's `~/.trae/AGENTS.md` and Codex's `~/.codex/AGENTS.md` to the shared repository file, so subsequent source edits propagate without copying.
2. Resolve reported conflicts explicitly; the script preserves existing files and links. Re-run report-only mode and use the client's prompt inspection when available to verify that it loads the shared instructions.
3. Cursor's global User Rules are client-managed settings, separate from its skill directories. Use a rule that requires reading and following `~/agent-config/AGENTS.md` before work, and verify the current User Rules through Cursor when changing this integration. Keep this source-reading rule instead of maintaining a second copy of the instruction body. Do not infer global instruction loading from a `~/.cursor/skills` or `~/.agents/skills` link.

## Commit and report

1. Review the final diff and preserve unrelated changes.
2. Commit a focused change and push the current branch when the request includes completing or maintaining this repository.
   - Guard against non-interactive credential-helper hangs when pushing over HTTPS: disable interactive prompts (`GIT_TERMINAL_PROMPT=0` and `GCM_INTERACTIVE=never`) and use a short timeout rather than leaving a slow or stalled HTTPS push running.
   - If an HTTPS `origin` push stalls, times out, or fails authentication, cancel it promptly and test GitHub SSH (`ssh -T -o BatchMode=yes -o ConnectTimeout=5 git@github.com`); when SSH is authenticated, push directly to `git@github.com:<owner>/<repo>.git` and update the tracking ref via SSH (`git fetch git@github.com:<owner>/<repo>.git <branch>:refs/remotes/origin/<branch>`) instead of `git fetch origin` when HTTPS is unreachable.
   - Verify local `HEAD` and the remote branch match.
3. After pushing from a host other than `nas`, if `nas` is reachable via SSH (`ssh -o BatchMode=yes -o ConnectTimeout=3 nas`), sync `/root/agent-config` on `nas` with `git -C /root/agent-config pull --ff-only origin main` (and run `bash /root/agent-config/skills/personal-skill-management/scripts/sync-skill-links.sh --apply --prune-stale` on `nas` when skills were added, renamed, or removed). If `nas` is unreachable or its working tree is not clean, skip syncing without failing and note it in the report.
4. Report changed skill paths, documentation or routing updates, focused validation performed, meaningful unverified areas, commit hash, push result, and any remaining user action.
