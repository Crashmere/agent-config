# 来源与改编决策

本技能围绕用户需求重组了方法体系，旨在忠实还原多款游戏的主线剧情、贴合原作风格、充分利用攻略与视频，并合理分配详略。整套工作流以独立撰写的中文指导统一表述，无需安装或调用任何上游技能。以下作者仓库已于 2026-10-06 核查；其代码与运行环境均非本技能依赖。

| 上游来源及核查版本 | 采纳要素 | 排除或改造要素 |
|---|---|---|
| [jwynia/agent-skills](https://github.com/jwynia/agent-skills/tree/e02ec7e226a6e4f8419fd3b88a1d8e472d421b32) 中的 media-adaptation、shared-world 与 prose-style | 分析情绪与冲突结构；通过来源、事实类别与关联条目维护世界观设定；分层次诊断平淡行文、过度修饰、节奏单调与叙述声音漂移，区分刻意风格与机械规则 | 不替换原作世界观，也不把原创性置于忠实度之上。将 prose-style 的纯诊断定位改造为本技能内的诊断与修订，不引入永久报告、多人审批或上游 Deno 脚本 |
| [PenglongHuang/chinese-novelist-skill](https://github.com/PenglongHuang/chinese-novelist-skill/tree/cb6c3e7d0563c6a685e6539ea642642ab98855d7) | 章节规划、动笔前重读前文、人物状态、术语与揭示时机、续写及语言修订 | 不采纳固定 10–50 章、每章 3000–5000 字、强制开篇高潮/章末钩子，或通用人物重塑规则 |
| [zenstory-ai/oh-story-claudecode](https://github.com/zenstory-ai/oh-story-claudecode/tree/87f2e7e223077023e0b0c0796d5704c1b0b02088) 中的 story-long-write | 区分规划范围与正文范围；追踪文件状态；要求细节承载信息与后果，避免机械情绪动作 | 不采纳爽点配额、强制新增障碍、多代理运行时系统、单轮章数上限或复杂脚本事务系统 |
| 同版本的 [story-deslop](https://github.com/zenstory-ai/oh-story-claudecode/blob/87f2e7e223077023e0b0c0796d5704c1b0b02088/skills/story-deslop/SKILL.md) | 依据作品风格判断；保护伏笔与剧情功能；诊断套话、动作重复、情绪拖沓、节奏、对话、章末拔高与过度解释并局部修订 | 用原作风格优先取代默认口语化网文声音。不采纳零容忍禁词/禁标点、句长或删减比例指标、分级 Gate、脚本/子代理依赖、对照报告或跨书作者记忆 |
| [op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh/blob/f4518a8eab97b8bfebc66a89d34320a89bef6930/SKILL.md) | 保留信息、否定、条件与确定度；贴合既有叙述声音；将模式视为语境线索；做有效小改、保留好段落并交付终稿 | 将文章编辑方法迁移至游戏小说，不因题材是虚构作品就扩大润色权限。不照搬全部 31 类目或强加说明文语调；不随小说交付检查记录 |
| [Elowwwen/Fanfic-background-assistant](https://github.com/Elowwwen/Fanfic-background-assistant/tree/0b5da382b5f5d0150b406bc66bfbc0c4aaa11e3f) | 区分事实、推论与作者选择；核实来源；增量维护背景资料 | 其“仅做调研、不写剧情”的边界不适用于本技能；本技能在原作事实边界内完成小说写作 |

主要参考文件：

- `jwynia/agent-skills`：`skills/creative/fiction/application/media-adaptation/SKILL.md`、`skills/creative/fiction/application/shared-world/SKILL.md`、`skills/creative/fiction/craft/prose-style/SKILL.md`。
- `PenglongHuang/chinese-novelist-skill`：`SKILL.md`、`references/guides/chapter-guide.md`、`references/guides/character-building.md`。
- `zenstory-ai/oh-story-claudecode`：`skills/story-long-write/SKILL.md`、`skills/story-long-write/references/writing-craft.md`、`skills/story-deslop/SKILL.md`、`skills/story-deslop/references/style-resolution.md`、`skills/story-deslop/references/deslop-gates.md`。
- `op7418/Humanizer-zh`：`SKILL.md`（元数据修订 `2026-09-23`）。
- `Elowwwen/Fanfic-background-assistant`：`fanfic-background-assistant/SKILL.md`、`fanfic-background-assistant/references/research-and-risk.md`。

新增的领域约束包括：版本与路线隔离、主线事件到章节的覆盖表、分离的角色认知与读者揭示边界、游戏机制的文学转化、原作风格档案、视频场景证据以及叙事详略决策。减少套话行文的方法整合于 `prose-revision.md`，供写作与复核共享。确定度保护覆盖角色误信、猜测、承诺与观察时机，以防润色改变剧情。示例均为面向本技能原创的教学段落。

场景与过渡展开、在动作原发处扩写，以及扩写后对空间、手持物件、认知与段落指代的核查，均源自实际长篇修订中反复出现的问题。后续轮次补充了依据整体阅读体验选择修订力度、保留文献背后人物的自身处境、核查回忆与呼应，以及对照新旧正文实际效果。再往后的修订补充了新读者理解缺口——先见其物后出其名、动机只存在于玩家脑海、回忆缺乏铺垫、回顾视角泄露后知、名称跨章漂移与游戏外词汇混入——以及攻略腔成因、全书句式惯性、进一步修订的基线比对、外部文档写回与交接流程。这些经验用于启发判断，而非穷举式写作清单；它们不将本技能绑定到单一作品的视角、章数、篇幅、意象或游戏机制，改动量也不是质量指标。

应用户要求，最终作品只交付小说正文。上游方案中的永久调研库与诊断报告改为按需用于当前任务的独立临时记录，不随作品交付。后续维护应遵循上述职责与用户当前需求，不得仅因上游源码变更而重新引入冲突套路或外部依赖。

保留的许可证与归属声明见[第三方声明](../THIRD_PARTY_NOTICES.md)。以上来源仅关乎工作流方法，不构成任何未来游戏剧情的考据证据；每部改编作品均须建立独立项目调研。
