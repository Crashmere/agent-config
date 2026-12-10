# Zero-Dependency Motion Recipes

Consult this reference in **Stage 2** (when prototyping interactive feel) and **Stage 4** (when implementing micro-interactions). It codifies a portable, zero-dependency motion grammar built on CSS custom properties, CSS Transitions/Animations, and Web Animations API (WAAPI), matched to lean React and Vue codebases that avoid Tailwind or heavy runtime animation packages.

## 1. Stack and adoption boundaries

- **Reuse existing primitives first**: Before adding new helpers, inspect the repository for an existing motion module (such as `motion.tsx`, `motion.css`, `motion.ts`, or timing variables in `tokens.css`) and extend or harmonize it rather than creating a parallel layer.
- **Zero-dependency default**: Do not add `framer-motion`, `motion`, `gsap`, or Tailwind solely for UI transitions unless the project already depends on them.
- **Scope by surface role**:
  - Apply full Layer-1 primitives to high-frequency interactive workspaces, media libraries, and playback shells.
  - Keep text-editing canvases, long-form reading page turns, audio/video playback main loops (mobile heat/battery budget), and lightweight ops or table utilities quiet and minimal (`140-160ms` simple transitions and `tabular-nums` only).
- **Accessibility and focus hygiene**:
  - Honor `@media (prefers-reduced-motion: reduce)` and `matchMedia('(prefers-reduced-motion: reduce)')` in every JS-driven animation.
  - Mark exiting overlays and collapsed regions with `inert` and `aria-hidden` so keyboard shortcuts and clicks cannot hit departing controls.
  - Never rely on browser focus outlines or Tab-order workarounds; preserve global `AGENTS.md` keyboard and focus rules.

## 2. Motion tokens and pattern mapping

Define or align to these compact timing tokens in the project's `tokens.css` or `motion.css`:

```css
:root {
  --motion-fast: 140ms;
  --motion-standard: 220ms;
  --motion-reveal: 240ms;
  --motion-exit: 160ms;
  --motion-ease: cubic-bezier(0.22, 1, 0.36, 1);
}
```

Choose the smallest pattern that preserves spatial continuity:

| Interaction trigger | Pattern | Key engineering constraint |
|---|---|---|
| Active tab, segmented control, or sidebar highlight shifts | **Sliding indicator** (`::before` + CSS vars) | Measure via `offsetLeft`/`offsetTop` chain (immune to `:active` press scale); use `0ms` duration on initial measurement so the pill never flies in from `(0, 0)`. |
| Overlay, menu, drawer, toast, or selection dock unmounts | **Exit-safe presence** | React: hold departing node for `exitMs` with an `epoch` key so reopened forms never inherit departing draft state. Vue: use native `<Transition>`. Always set `inert` while exiting. |
| Inline error banner, filter panel, accordion, or deleted row | **Grid height collapse** (`0fr <-> 1fr`) | Inner wrapper needs `min-height: 0; overflow: hidden` and `inert` when closed. Avoid animating pixel `max-height`. |
| Button label, copy feedback, or header status swaps (`Start -> Verifying -> Done`) | **Blur-opacity micro-swap** | Keep to `140-180ms` and `blur(3px)` on small inline elements only; skip initial mount so page load never blurs in. |
| Prominent KPI, balance, selection count, or pantry total updates | **Rolling digit reel** | Wrap in `tabular-nums`; key digit slots from the right (units place = `0`) so `9 -> 10` adds a leading column smoothly; keep `aria-label` on the outer span. |
| Batch delete, archive, or code copy confirmation | **In-place reversible feedback** | Collapse deleted rows into an inline Undo bar (or Vue `<TransitionGroup>` FLIP move); pair `Copy -> Copied` with a brief highlight wash over the copied block. |
| Detached floating toolbar, timeline jump, or custom FLIP | **Cancellable WAAPI helper** | Track active `Animation` in a `WeakMap` and `.cancel()` before starting the next; commit first position before enabling transitions on reused detached nodes. |

## 3. Shared CSS foundation

Adapt class prefixes and colors to the target repository's token naming:

```css
/* Smooth height collapse */
.motion-collapse {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition:
    grid-template-rows var(--motion-reveal) var(--motion-ease),
    opacity var(--motion-fast) ease;
}
.motion-collapse.is-open { grid-template-rows: 1fr; opacity: 1; }
.motion-collapse-inner { min-height: 0; overflow: hidden; }

/* Shared sliding indicator for tabs / segmented controls */
.motion-tabs {
  position: relative;
  isolation: isolate;
}
.motion-tabs::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  width: var(--motion-indicator-width, 0px);
  height: var(--motion-indicator-height, 0px);
  transform: translate(var(--motion-indicator-x, 0px), var(--motion-indicator-y, 0px));
  border-radius: var(--motion-indicator-radius, 8px);
  background: var(--motion-indicator-color, currentColor);
  opacity: var(--motion-indicator-visible, 0);
  pointer-events: none;
  z-index: -1;
  transition:
    transform var(--motion-indicator-duration, 0ms) var(--motion-ease),
    width var(--motion-indicator-duration, 0ms) var(--motion-ease),
    height var(--motion-indicator-duration, 0ms) var(--motion-ease),
    opacity var(--motion-fast) ease;
}

/* Tactile press feedback */
.motion-press:active:not(:disabled) {
  scale: 0.96;
  transition-duration: 70ms;
}

/* Small inline status / button label blur-swap */
.motion-blur-in {
  display: inline-flex;
  align-items: center;
  gap: inherit;
  animation: motion-blur-in 170ms var(--motion-ease) both;
}
@keyframes motion-blur-in {
  from { opacity: 0; filter: blur(3px); transform: scale(0.97); }
  to { opacity: 1; filter: blur(0); transform: scale(1); }
}

/* Validation error horizontal shake */
.motion-shake { animation: motion-shake 260ms var(--motion-ease); }
@keyframes motion-shake {
  0%, 100% { transform: translateX(0); }
  20% { transform: translateX(-5px); }
  45% { transform: translateX(4px); }
  70% { transform: translateX(-2px); }
}

/* Vertical digit reel */
.motion-number {
  display: inline-flex;
  align-items: center;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.motion-digit-window {
  display: inline-flex;
  height: 1em;
  line-height: 1;
  overflow: hidden;
}
.motion-digit-track {
  display: flex;
  flex-direction: column;
  transform: translateY(calc(var(--digit, 0) * -1em));
  transition: transform var(--motion-reveal) var(--motion-ease);
}

@media (prefers-reduced-motion: reduce) {
  .motion-collapse,
  .motion-tabs::before,
  .motion-digit-track { transition: none; }
  .motion-blur-in,
  .motion-shake { animation: none; }
  .motion-press:active { scale: 1; }
}
```

## 4. React 19 primitives (`motion.tsx`)

Canonical zero-dependency primitives for React repositories (keep `epoch` keying in `MotionPresence` so reopening an editor or dialog never reuses departing local state):

```tsx
import {
  createContext, useContext, useEffect, useLayoutEffect, useState,
  useSyncExternalStore, type CSSProperties, type ComponentPropsWithRef, type ReactNode,
} from "react";

const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";
const PresenceContext = createContext(true);
type MotionStyle = CSSProperties & Record<`--${string}`, string | number>;

export function useReducedMotion() {
  return useSyncExternalStore(
    (cb) => {
      const q = window.matchMedia(REDUCED_MOTION_QUERY);
      q.addEventListener("change", cb);
      return () => q.removeEventListener("change", cb);
    },
    () => window.matchMedia(REDUCED_MOTION_QUERY).matches,
    () => true,
  );
}

export function MotionPresence({
  present, children, variant = "overlay", exitMs = 160,
}: { present: boolean; children: ReactNode; variant?: string; exitMs?: number }) {
  const parentPresent = useContext(PresenceContext);
  const reduced = useReducedMotion();
  const [retained, setRetained] = useState<ReactNode>(present ? children : null);
  const [state, setState] = useState({ present, epoch: 0 });
  if (present !== state.present) {
    setState({ present, epoch: state.epoch + (present ? 1 : 0) });
  }
  useLayoutEffect(() => { if (present) setRetained(children); }, [present, children]);
  useEffect(() => {
    if (present) return;
    if (reduced) { setRetained(null); return; }
    const id = window.setTimeout(() => setRetained(null), exitMs);
    return () => window.clearTimeout(id);
  }, [present, reduced, exitMs]);
  if (!present && (reduced || retained === null)) return null;
  const active = parentPresent && present;
  return (
    <PresenceContext.Provider value={active}>
      <div key={state.epoch} className="motion-presence" data-presence={present ? "present" : "exiting"}
        data-motion={variant} style={{ "--motion-exit-duration": `${exitMs}ms` } as MotionStyle}
        inert={!active} aria-hidden={!active || undefined}>
        {present ? children : retained}
      </div>
    </PresenceContext.Provider>
  );
}

export function CollapsibleRegion({
  open, children, className = "", ...props
}: ComponentPropsWithRef<"div"> & { open: boolean; children: ReactNode }) {
  const active = useContext(PresenceContext) && open;
  return (
    <div {...props} className={`motion-collapse ${open ? "is-open" : ""} ${className}`.trim()}>
      <PresenceContext.Provider value={active}>
        <div className="motion-collapse-inner" inert={!active} aria-hidden={!active || undefined}>{children}</div>
      </PresenceContext.Provider>
    </div>
  );
}

export function BlurSwap({ swapKey, children }: { swapKey: string | number; children: ReactNode }) {
  const [state, setState] = useState({ key: swapKey, changed: false });
  if (swapKey !== state.key) setState({ key: swapKey, changed: true });
  return <span key={swapKey} className={state.changed ? "motion-blur-in" : undefined}>{children}</span>;
}

const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
export function RollingNumber({ value, className = "" }: { value: string; className?: string }) {
  const chars = [...value];
  let digitSlot = chars.filter((c) => c >= "0" && c <= "9").length;
  return (
    <span className={`motion-number ${className}`.trim()} aria-label={value}>
      {chars.map((ch, idx) => {
        if (ch < "0" || ch > "9") return <span key={`s-${idx}`} aria-hidden="true">{ch}</span>;
        const slot = --digitSlot;
        return (
          <span key={`d-${slot}`} className="motion-digit-window" aria-hidden="true">
            <span className="motion-digit-track" style={{ "--digit": Number(ch) } as MotionStyle}>
              {DIGITS.map((d) => <span key={d}>{d}</span>)}
            </span>
          </span>
        );
      })}
    </span>
  );
}
```

For `useSlidingIndicator`, climb `offsetParent` up to the tab container (ignoring button press transforms), observe the container and buttons with `ResizeObserver` + `MutationObserver`, schedule measurements via `requestAnimationFrame`, and set `--motion-indicator-duration` to `0ms` until the first non-zero width is recorded.

## 5. Vue 3 primitives (`motion.ts`)

Vue 3 ships `<Transition>` and `<TransitionGroup>` natively, so do not re-implement `MotionPresence` or list FLIP:

- **Overlays and status blur-swaps**: Use `<Transition name="motion-blur" mode="out-in">` (omitting `appear` prevents initial-mount blur flash). Bind CSS enter/leave transitions to `.motion-blur-enter-active` / `.motion-blur-leave-active`.
- **List reorder and undo restore**: Use `<TransitionGroup name="motion-list">` with `.motion-list-move { transition: transform var(--motion-standard) var(--motion-ease); }`.
- **Sliding indicator composable**: Mirror the React `offsetParent` + `ResizeObserver` + `0ms`-first-measure pattern inside `watchEffect` + `onBeforeUnmount`, returning reactive CSS custom properties bound to `:style`.
- **Cancellable WAAPI and detached floating-element guard**:

```ts
const activeAnimations = new WeakMap<HTMLElement, Animation>();

export function animateInterruptible(
  el: HTMLElement | null | undefined,
  frames: Keyframe[],
  duration = 160,
  easing = "cubic-bezier(0.22, 1, 0.36, 1)",
) {
  if (!el) return;
  activeAnimations.get(el)?.cancel();
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const anim = el.animate(frames, { duration, easing });
  activeAnimations.set(el, anim);
  anim.onfinish = () => activeAnimations.delete(el);
}
```

When a detached floating toolbar or popover reuses one DOM element across selections (such as a rich-text bubble menu), strip its transition class on hide/show, commit the initial coordinates (`void el.offsetWidth`) inside `requestAnimationFrame`, and add the following-transition class only afterward so reopening never slides across the screen from the previous selection.

## 6. Signature choreography protocol (Tier-2 hero interactions)

When a module genuinely benefits from bespoke multi-stage choreography (such as a card stack dropping into a folder, an inline diff reflow, or a copy highlight sweep):

1. Keep a strict restraint budget: at most 1-2 signature interactions per product.
2. Write out the state machine before coding: trigger -> intermediate state -> settle -> reverse or mid-flight interrupt behavior.
3. Prototype in isolation during Stage 2 (interactive HTML or local dev route) and let the user click and tune duration, damping, and blur interactively; do not guess multi-stage 60fps timing solely from static screenshots or video frames.
