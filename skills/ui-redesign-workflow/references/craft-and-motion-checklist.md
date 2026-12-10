# Visual Craft and Smoothness Checklist

Use this checklist during **Stage 1 (UX & Aesthetic Critique)**, **Stage 2 (Interactive Prototypes)**, and **Stage 5 (Screenshot Visual Review)**. Adapt to the target product's brand and Design Tokens rather than forcing a single hardcoded palette.

## 1. Visual hierarchy and surface craft

- **Token discipline**: Drive colors, typography, radii, elevation, and z-index layers from shared Design Tokens (`tokens.css` or project theme) rather than ad-hoc hex values or magic z-index numbers.
- **Typography and numeric alignment**: Distinguish primary title, metadata, and secondary labels by weight, scale, and contrast; use `tabular-nums` for counters, timestamps, dimensions, and progress indicators so numbers never jitter when updating.
- **Breathing room and low visual noise**: Remove redundant chrome, nested borders, and always-on heavy scrims/overlays over media. Keep default states quiet and highlight only active filters, primary CTAs, or meaningful differences.
- **Cohesive micro-states**: Design intentional empty states (icon/illustration, concise explanation, primary next action), non-jarring loading states, and clear error/retry states.

## 2. Interaction smoothness and continuity

- **Optimistic, non-blocking mutations**: Single-item actions (dismiss, toggle, tag, delete-to-trash) update locally without locking the entire grid or forcing serial full-page refetches; pair destructive/reversible actions with clear undo affordances.
- **State and context preservation**:
  - Never trigger full-page reloads or blank white flashes while refreshing data; keep previous valid content visible and guard stale requests (e.g. `AbortController`).
  - Maintain modal/drawer stacks (returning from a child confirmation or detail view restores the parent layer and scroll offset rather than dropping the user back to the list).
  - Sync meaningful navigation/filter/pagination state to the URL (`replaceState` for incremental filter/page changes) so refresh and back navigation preserve context.
- **Spatial continuity and motion grammar**: Keep transitions fast (`140-260ms`, smooth deceleration easing) and continuous so the eye tracks where controls move. Prefer shared sliding indicators over abrupt active-color toggles; use smooth height transitions (`grid-template-rows` or FLIP) for expandable panels, inline errors, and list collapses; use brief blur-opacity micro-swaps (`140-180ms`) for small inline status/button state changes (`Saving -> Saved`, `Copy -> Copied`); pair high-visibility counters with `tabular-nums` (and optional vertical digit reels for prominent KPIs or selection totals); and prefer in-place collapsible undo affordances over jarring row jumps.
- **Interruptibility, restraint, and runtime budget**: Transitions must be interruptible and never block rapid consecutive clicks. Animate GPU-composited properties (`transform`, `opacity`, and small-area short-lived `filter: blur()`); avoid continuous blur loops, heavy shadows, or theatrical choreography inside text editors, long-form reading surfaces, battery-sensitive playback views, or lightweight table/ops tools. Reserve bespoke multi-stage choreography (such as card-stack folder drops or custom diff morphs) for at most 1-2 signature interactions per product, tuned in an interactive prototype. Always respect `prefers-reduced-motion` and set `inert` on exiting or collapsed subtrees.

## 3. Dual-platform native ergonomics

- **Desktop (`1440×900`, `1100×800`)**:
  - Avoid multi-line header wrapping or orphaned single buttons at intermediate widths (`1024–1280px`).
  - Support fast keyboard workflows (`Esc` layered dismissal, `/` or `⌘K` search, arrow navigation) while strictly respecting active text inputs, IME composition, modifier keys, and project keyboard/focus rules in `AGENTS.md`.
- **Mobile (`390×844`)**:
  - Design for mobile-native ergonomics instead of shrinking desktop tables/dialogs: use bottom sheets for secondary panels/pickers, single-row horizontally scrollable filter pills, and multi-column compact grids where appropriate.
  - Enforce `>= 44×44px` touch targets on module controls without leaking oversized rules into unrelated compact badges, and use `>= 16px` input font sizes to prevent mobile browser auto-zoom.

## 4. Visual screenshot inspection gates (Stage 5)

When inspecting desktop and mobile screenshots via `read_file`:
1. Confirm zero text clipping, unintended wrapping, overlapping controls, or viewport overflow.
2. Judge aesthetic balance: alignment, card/list rhythm, contrast on both light and dark surfaces, and icon/label spacing.
3. Verify key interactive states (empty/loaded, active filter, modal/drawer open, mobile bottom sheet) look crafted rather than patched.
