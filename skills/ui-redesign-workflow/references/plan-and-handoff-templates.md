# Plan Tracking and Session Handoff Templates

## 1. Whole-product redesign plan template (Mode A)

Store this in a persistent Markdown file (e.g., `docs/ui-redesign-plan.md` or an artifact path) or sync it to Yuyan via `yuyan-doc` if the user specifies a Yuyan document.

```markdown
# <Product Name> UI Redesign Plan

## Design Baseline & Invariants
- **Visual System / Tokens**: <token file paths, light/dark surface palette, typography, z-index scale>
- **Shared Interaction Invariants**: <keyboard/focus rules, modal stack rules, URL sync, non-destructive/undo rules>
- **Verification Environment**: <local dev/isolated E2E command, read-only preview rules, desktop/mobile viewports>

## Module Backlog

| Order | Module | Scope / Key Files | Tier | Status | Notes |
|---|---|---|---|---|---|
| 1 | <Module A> | `<paths>` | L3 | `completed` | <commit / summary> |
| 2 | <Module B> | `<paths>` | L2 | `next` | <focus areas> |
| 3 | <Module C> | `<paths>` | L2 | `pending` | — |

Status lifecycle: `pending` -> `auditing` -> `prototyping` -> `aligned` -> `verified` -> `completed`
```

---

## 2. Ready-to-copy fresh-session handoff prompt (Stage 6)

Output a self-contained handoff block at the end of a session (especially after completing 1–2 modules) so the user can paste it directly into a new conversation without re-explaining context or repeating setup instructions.

**Authoring rules for the handoff prompt**:
- Write the handoff prompt in the **user's conversation language** (for example, Chinese when conversing in Chinese).
- Keep it self-contained, concise, and immediately actionable inside a fenced `text` or `markdown` block so the user can copy with one click.
- Include only verified file paths, doc IDs/paths, commit hashes, token/pattern anchors, and environment details directly observed in the current session.
- Explicitly invoke `$ui-redesign-workflow` and restate the anti-drift gates (`L2/L3` tier, dual-track audit, `generative_ui` HTML prototypes, `ask_question` alignment, full-stack freedom, and dual-viewport screenshot verification).

### Template (adapt to user's language)

```markdown
使用 $ui-redesign-workflow 推进下一阶段 UI 重构，延续既定设计规范与高标准重塑节奏（不要退化为单纯修 Bug）。

### 上下文锚点
- **目标仓库 / 工作区**：`<repo-path>`（当前基线提交：`<commit-hash>`）
- **总重构计划文档**：`<local-plan-path 或 Yuyan doc URL/ID>`（已完成模块：`<completed-modules>`）
- **已确立的设计基准与复用组件**：
  - Design Tokens / 样式基准：`<token-and-style-paths>`
  - 可复用交互模式与组件：`<shared-components-and-conventions>`
- **测试与环境边界**：`<线上只读预览方式 / 本地隔离验证命令与端口 / 约束>`

### 本次任务目标
- **目标模块**：`<Next Module Name>`（关联文件：`<key-files>`）
- **改造等级**：`<L2 结构重组 / L3 彻底重塑>`（默认按重塑体验推进，不仅限于修补现有问题）

### 执行要求（请严格按阶段推进）
1. 先执行 **只读双端体验与源码诊断**（桌面 `1440×900` / `1100×800` + 移动 `390×844`），分别列出「Part A 基线缺陷（重构时顺手必清）」与「Part B 第一性原理体验与美学诊断」；**本轮暂不改业务代码**。
2. 针对 Part B，提出 **2–3 套有结构性差异的新界面/交互方案**，并用 **`generative_ui` 渲染可交互 HTML 原型**供我挑选。
3. 待我选定方向后，通过 **逐项 `ask_question`** 对齐关键交互与全栈接口/数据边界，确认后再实施重构并完成双端截图视觉复核。
```
