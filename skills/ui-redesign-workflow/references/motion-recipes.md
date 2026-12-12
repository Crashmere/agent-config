# 零依赖动效配方

在 **第 2 阶段**（原型验证交互手感）和 **第 4 阶段**（实现微交互）查阅本参考。本文沉淀了一套可移植、零依赖的动效语法，基于 CSS 自定义属性、CSS Transitions/Animations 与 Web Animations API（WAAPI），适配不引入 Tailwind 或重型运行时动画库的精简 React 与 Vue 代码库。

## 1. 技术栈与采用边界

- **优先复用现有原语**：新增辅助代码前，先检查仓库是否已有动效模块（如 `motion.tsx`、`motion.css`、`motion.ts` 或 `tokens.css` 中的时序变量），优先扩展或统一，不要另起一套平行层。
- **默认零依赖**：除非项目本来就已依赖，否则不要单纯为 UI 过渡引入 `framer-motion`、`motion`、`gsap` 或 Tailwind。
- **按界面角色分级应用**：
  - 高频交互工作台、媒体库与播放壳层可完整采用第一层原语。
  - 文本编辑画布、长文阅读翻页、音视频播放主循环（移动端发热与续航预算）以及轻量运维/表格工具应保持克制极简（仅用 `140-160ms` 简单过渡与 `tabular-nums`）。
- **无障碍与焦点卫生**：
  - 在所有 JS 驱动动画中同时遵守 `@media (prefers-reduced-motion: reduce)` 与 `matchMedia('(prefers-reduced-motion: reduce)')`。
  - 对退场中的浮层与折叠区域标记 `inert` 与 `aria-hidden`，防止快捷键或点击误触正在离开的控件。
  - 切勿依赖浏览器焦点外框或 Tab 顺序变通方案；严格遵守全局 `AGENTS.md` 中的键盘与焦点规则。

## 2. 动效 Tokens 与模式映射

在项目的 `tokens.css` 或 `motion.css` 中定义或对齐以下精简时序 Tokens：

```css
:root {
  --motion-fast: 140ms;
  --motion-standard: 220ms;
  --motion-reveal: 240ms;
  --motion-exit: 160ms;
  --motion-ease: cubic-bezier(0.22, 1, 0.36, 1);
}
```

选用能保持空间连续性的最小模式：

| 交互触发场景 | 模式 | 关键工程约束 |
|---|---|---|
| 激活 Tab、分段控件或侧边栏高亮切换 | **滑动指示条**（`::before` + CSS 变量） | 通过 `offsetLeft`/`offsetTop` 链测量（不受 `:active` 按压缩放干扰）；首次测量使用 `0ms` 时长，避免指示块从 `(0, 0)` 飞入。 |
| 浮层、菜单、抽屉、Toast 或多选底栏卸载 | **安全退场驻留** | React：按 `exitMs` 驻留退场节点并用 `epoch` 作为 key，防止重新打开表单时继承退场草稿状态。Vue：使用原生 `<Transition>`。退场期间始终设置 `inert`。 |
| 行内错误横幅、筛选面板、手风琴或已删除行 | **网格高度折叠**（`0fr <-> 1fr`） | 内层容器须设 `min-height: 0; overflow: hidden`，关闭时加 `inert`。避免用固定像素 `max-height` 做动画。 |
| 按钮文案、复制反馈或顶栏状态切换（`Start -> Verifying -> Done`） | **模糊-透明度微切换** | 仅用于小型行内元素，控制在 `140-180ms` 与 `blur(3px)`；跳过首次挂载，避免首屏加载时整体模糊入场。 |
| 核心 KPI、余额、已选数量或库存总数更新 | **滚动数字轮** | 外层使用 `tabular-nums`；数字位从右向左分配 key（个位为 `0`），使 `9 -> 10` 平滑新增高位列；外层 span 保留完整 `aria-label`。 |
| 批量删除、归档或代码复制确认 | **就地可逆反馈** | 将被删行折叠为行内撤销条（或 Vue `<TransitionGroup>` FLIP 位移）；`Copy -> Copied` 配合对复制代码块的一闪高亮扫过。 |
| 独立浮动工具条、时间轴跳转或自定义 FLIP | **可中断 WAAPI 辅助函数** | 用 `WeakMap` 追踪当前 `Animation`，启动新动画前先 `.cancel()`；复用独立浮层节点时先提交初始位置再启用过渡。 |

## 3. 共享 CSS 基础层

按目标仓库的 Token 命名习惯适配类名前缀与颜色：

```css
/* 平滑高度折叠 */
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

/* Tab / 分段控件共享滑动指示条 */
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

/* 轻触按压反馈 */
.motion-press:active:not(:disabled) {
  scale: 0.96;
  transition-duration: 70ms;
}

/* 小型行内状态 / 按钮文案模糊切换 */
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

/* 校验失败水平抖动 */
.motion-shake { animation: motion-shake 260ms var(--motion-ease); }
@keyframes motion-shake {
  0%, 100% { transform: translateX(0); }
  20% { transform: translateX(-5px); }
  45% { transform: translateX(4px); }
  70% { transform: translateX(-2px); }
}

/* 竖向滚动数字轮 */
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

## 4. React 19 原语（`motion.tsx`）

适用于 React 仓库的标准零依赖原语（保留 `MotionPresence` 中的 `epoch` key，确保重新打开编辑器或弹窗时不会复用正在退场的局部状态）：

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

对于 `useSlidingIndicator`，沿 `offsetParent` 向上累算至 Tab 容器（规避按钮按压 transform 影响），使用 `ResizeObserver` + `MutationObserver` 监听容器与按钮，通过 `requestAnimationFrame` 调度测量，并在记录到首个非零宽度前将 `--motion-indicator-duration` 保持为 `0ms`。

## 5. Vue 3 原语（`motion.ts`）

Vue 3 原生内置 `<Transition>` 与 `<TransitionGroup>`，因此不要重复造 `MotionPresence` 或列表 FLIP：

- **浮层与状态模糊切换**：使用 `<Transition name="motion-blur" mode="out-in">`（不加 `appear` 以避免首屏挂载模糊闪烁），并将 CSS 入场/退场过渡绑定到 `.motion-blur-enter-active` / `.motion-blur-leave-active`。
- **列表重排与撤销恢复**：使用 `<TransitionGroup name="motion-list">`，配合 `.motion-list-move { transition: transform var(--motion-standard) var(--motion-ease); }`。
- **滑动指示条组合式函数**：在 `watchEffect` + `onBeforeUnmount` 中镜像 React 的 `offsetParent` + `ResizeObserver` + 首帧 `0ms` 模式，返回绑定到 `:style` 的响应式 CSS 自定义属性。
- **可中断 WAAPI 与独立浮动元素防护**：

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

当独立浮动工具条或气泡菜单在多次选区之间复用同一个 DOM 元素（例如富文本气泡菜单）时，隐藏/显示时先移除其过渡类名，在 `requestAnimationFrame` 内提交初始坐标（`void el.offsetWidth`），之后再挂回跟随过渡类名，避免重新打开时从上一次选区位置横跨屏幕飞过来。

## 6. 标志性编排协议（第二层核心交互）

当某模块确实能从定制多阶段编排中获益（如卡片堆落入文件夹、行内 diff 重排或复制高亮扫过）：

1. 严守克制预算：每个产品最多 1–2 处标志性交互。
2. 编码前先写出完整状态机：触发 -> 中间态 -> 落定 -> 反向或中途打断行为。
3. 在第 2 阶段单独做原型验证（可交互 HTML 或本地开发路由），让用户亲自点击并交互调校时长、阻尼与模糊度；不要仅凭静态截图或视频帧去盲猜多阶段 60fps 节奏。
