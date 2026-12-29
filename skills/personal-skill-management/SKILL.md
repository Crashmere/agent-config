---
name: personal-skill-management
description: "管理、审校、同步和改进个人 Skill 与 agent-config 仓库，涵盖指令归属划分与冲突处理。"
---

# 个人 Skill 管理

将 `https://github.com/Crashmere/agent-config` 作为用户全局 `AGENTS.md` 与个人维护 Skill 的版本控制主仓库。优先从本 Skill 和仓库文件重建持久化上下文，而不是依赖历史对话。

## 仓库契约

- 若 `~/agent-config` 存在则作为默认检出目录使用；否则定位或克隆 `Crashmere/agent-config`。
- 所有个人 Skill 存放在 `skills/<skill-name>/`，并以这些目录为唯一数据源。
- 维护个人 Skill 内容、`AGENTS.md` 及本仓库支持文档时，遵循全局 `AGENTS.md` 中的默认中文编写策略与例外约定。
- 仓库仅存放用户的全局指令与个人 Skill。不要纳入凭据、运行态数据、缓存、第三方已安装副本或臆测性的管理文件。
- `README.md` 使用中文维护精简目录，每个 Skill 条目只直接链接到其 `SKILL.md`。
- 保留无关文件和用户已有修改。

## 编辑前先确定归属

1. 先读取相关指令文件，再快速浏览仓库内及当前可用 Skill 的名称与描述；仅对少数可能重叠的 Skill 读取完整正文。
2. 将常驻行为、安全边界、通用工作流偏好和稳定环境约束写入 `AGENTS.md`；项目专属约束放在对应项目层。
3. 当新行为属于现有 Skill 的核心职责时，扩展该 Skill；当已有 Skill 拥有可复用能力时，直接引用它；仅在存在独立触发场景与职责边界时新建 Skill。
4. 明确每个 Skill 的核心职责。跨 Skill 依赖若影响调用或执行，必须点明；不要在多处重复维护同一套命令、流程或策略。
5. 将用户的新需求或建议整合进现有 Skill 时，先读取当前指令（`SKILL.md` 及相关参考文档），假设用户未必记得全部已有规则。逐条判断增量价值：不重复已有内容，只把真正的新增规则与现有指引自然融合，清理过时表述；如存在明显冲突，先停下来向用户说明。
6. 进行实质性结构调整前，简要说明归属与复用决策。

## 创建或重构 Skill

1. 新建 Skill 或大幅重构时，若当前客户端可用 `skill-creator` 则优先使用；否则按本 Skill 契约与 `scripts/audit-repo.py` 执行。新 Skill 统一初始化在 `~/agent-config/skills` 下。
2. 目录名使用全小写连字符格式，并与 frontmatter 的 `name` 保持一致。将 `description` 视为稀缺的常驻路由元数据：使用一句精炼中文，通常不超过 160 字符，只包含核心能力与可区分的触发词。将功能清单、操作流程、排除项、委派细节和运维指引写入正文。
3. 必须包含 `agents/openai.yaml`。其他资源仅在具有复用价值时添加，清理占位符和无用文件。
4. 落实渐进式披露（progressive disclosure）：
   - 在 `SKILL.md` 中保留核心决策、主流程、资源导航与安全边界；
   - 将低频、平台特定、服务商特定、进阶或细分场景的操作步骤移至 `references/` 下由正文直接链接的文件；
   - 将重复且确定性的操作封装到 `scripts/`，将仅用于输出的模板素材放入 `assets/`；
   - 写明何时需要读取或运行可选资源，避免过深的引用链，不要在没有明显上下文收益时把短内容强行拆散。
5. 仅在确实需要常驻引导时，在 `AGENTS.md` 添加简明路由或安全规则；切勿在 `AGENTS.md` 中复制 Skill 全文。

## 保护共享元数据预算

- 全部启用中的个人 Skill 描述总长度控制在 2,400 字符以内，单条通常不超过 160 字符；压缩描述时保住核心能力、罕见触发词、产品名以及区分相邻 Skill 的文件或 URL 特征词。
- 切勿编辑系统内置、插件自带、安装器管理或缓存的第三方 Skill 元数据来腾出预算，也不要仅为消除警告而牺牲有用能力。具体的 TRAE 渲染器探测命令与停用流程见 [references/repository-workflow.md](references/repository-workflow.md)。

## 完成对应收尾流程

- 涉及更新全局指令或 README、执行仓库校验、同步客户端链接、提交推送或汇报仓库变更时，阅读 [references/repository-workflow.md](references/repository-workflow.md)。运行 `scripts/audit-repo.py` 进行全仓校验（frontmatter、预算、链接、README 同步与客户端链接），并使用 `scripts/sync-skill-links.sh` 管理链接，不要手动逐个重建客户端符号链接。
- 当个人 Skill 或附带脚本在实际使用中失败，或所需 Skill 找不到/加载失败时，阅读 [references/maintenance.md](references/maintenance.md)。

## 边界

- 这里只管理用户自有 Skill。除非用户明确 fork，否则不要把系统内置、插件自带、安装器管理或第三方 Skill 纳入本仓库。
- 不要擅自扩大规则适用范围，也不要把单个产品的加载特性当成通用规范。
- 不要宣称 Skill 保留了原始对话；只沉淀长期有效的决策与工作流。
