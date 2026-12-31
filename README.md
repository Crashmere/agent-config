# agent-config

个人维护的全局 Agent 指令与 Skills。

个人 Skill 的说明、参考文档、元数据、模板指引、脚本注释/帮助文本以及本仓库共享 Agent 指令默认使用中文，除非用户明确指定或在 Skill frontmatter 中以 `metadata.authoring-language` 声明其他语言。必要的专有名称、界面标签、命令、标识符、匹配值与输出示例保留原样。上述默认规则不扩展到通用项目文档、技术方案文档、对话或其他面向用户的交付物。

## 全局指令

- [AGENTS.md](./AGENTS.md)：全局行为约束，涵盖 Python 环境安全、指令管理、软件安装、通用工作流、`doc-writing` 文档路由、测试与排查纪律、Web 键盘/焦点策略以及个人服务器入口规范。

Trae 与 Codex 通过符号链接共享此文件；Antigravity（全局 Skill 目录 `~/.gemini/config/skills`）与 Cursor 通过各自的全局规则在开始任务前读取此文件。维护全局指令后，按 `personal-skill-management` 流程检查并补齐客户端链接，后续内容更新无需复制。

## 配置与 Skill 维护

- [personal-skill-management](./skills/personal-skill-management/SKILL.md)：整理 Agent 指令，创建和维护个人 Skill，并同步更新本仓库、README、本机接入和 GitHub 版本。

## 技术设计与文档

- [doc-writing](./skills/doc-writing/SKILL.md)：指导技术方案设计权衡，以及技术方案文档、项目概览、复盘、技术回复、代码解释、注释与维护文档的编写和修订。
- [ui-redesign-workflow](./skills/ui-redesign-workflow/SKILL.md)：Web 产品 UI/UX 重塑与全栈体验重构工作流，涵盖双轨体验诊断、交互式 HTML 原型发散、逐项决策对齐、双端视觉截图验收与跨会话接力提示词生成。

## 开发环境与软件管理

- [python-environment](./skills/python-environment/SKILL.md)：管理项目级 Python 环境与依赖，并排查解释器、包导入及 Windows 原生模块或 DLL 问题。
- [software-installation](./skills/software-installation/SKILL.md)：选择合适的软件安装与卸载方式；在 macOS 上根据具体软件协调官方卸载流程与 Mole，并使用 Mole 辅助空间清理。

## 应用工作流

- [ai-calendar-import](./skills/ai-calendar-import/SKILL.md)：按需整理 AI 使用历史，提取日期与交流次数、归纳主题，保留指定来源标签，并将完整聊天与原始资料存入个人活动日历。
- [kino-import](./skills/kino-import/SKILL.md)：管理 Kino 个人影视库的电影/剧集入库、仅档案建档与历史观影迁移、馆藏诊断补全、多源元数据与高清海报目视核验、外挂字幕与 ASS 字体配置、洗版替换及合集影人整理。
- [yt-dlp-download](./skills/yt-dlp-download/SKILL.md)：使用 yt-dlp 搜索和完整下载 YouTube 视频，保存音轨、章节和字幕，处理大文件并行下载与安全续传，并核验最终媒体。
- [harry-mack-lilt](./skills/harry-mack-lilt/SKILL.md)：将 Harry Mack 等即兴说唱视频按完整互动版精剪为响度优化的 FLAC 单曲与 4K MV，生成中英双语逐字同步歌词（联动 `nas` 上 Lilt 的 SOFA 英文对齐引擎）并入库 Lilt 单曲集与歌单。
- [music-download](./skills/music-download/SKILL.md)：下载网易云单曲与歌单、录制或封装 Apple Music 音频，独立获取多来源歌词和专辑封面（默认约 1600 像素），并为本地音乐补全资料与核验文件。
- [the-pirate-bay](./skills/the-pirate-bay/SKILL.md)：通过 apibay.org 搜索电影及剧集种子、按画质与上传者筛选并获取磁力链接，以及在 SubHD 检索与匹配字幕并按需无损封装进 MKV（fork 自 `glittercowboy/taches-cc-resources`，保留英文原文）。
- [yuyan-doc](./skills/yuyan-doc/SKILL.md)：查找、创建和局部修改个人 Yuyan 文档，保留丰富格式与素材，支持文档内独立日历组件、可编辑画板、模板、目录、历史、单篇导出和按需本地排版预览。
- [game-guide](./skills/game-guide/SKILL.md)：从多语言网络资料全面收集游戏攻略，统一为简体中文版术语，按主题整理并通过 yuyan-doc 存入首页“游戏攻略”分组下该游戏的独立知识库。
- [game-novelization](./skills/game-novelization/SKILL.md)：贴合原作风格将核实后的游戏主线改编为独立中文小说，支持受控批次看视频、续写与多轮修订，只交付小说正文（指定 Yuyan 时归入“游戏小说”分组下的独立知识库）。
- [pdf-to-word](./skills/pdf-to-word/SKILL.md)：以内容质量和可编辑性为优先转换 PDF 为 Word，结合本地 OCR、结构重建与渲染复核，并持续沉淀新经验和通用工具。
- [translate-pdf](./skills/translate-pdf/SKILL.md)：结合上下文完整翻译 PDF，逐段审校原意、语气与可读性，并验证图文覆盖及排版；基于 wshuyi 的开源技能维护。
- [epub-polish](./skills/epub-polish/SKILL.md)：将本地或 Folio 书库中的 PDF（含扫描版 OCR）转为高准确度 EPUB，并逐部精校、拆卷与升级 EPUB 3 电子书，涵盖全书 OCR 与段落质检、个性化排版、完整元信息与高清封面核验，以及按需体检、原地替换与回传。
- [comfyui-operations](./skills/comfyui-operations/SKILL.md)：跨 Windows、macOS 和 Linux 安装、运行、维护与排查 ComfyUI，覆盖本地与云端 CLI、工作流、媒体处理、自定义节点及环境构建部署。
- [ns4pc](./skills/ns4pc/SKILL.md)：维护本机 PC 游玩 Switch 游戏环境（含 Eden 模拟器、`totk-pc-recomp` 等 PC 重编译版与 `TOTKNavi` 等工具），涵盖固件密钥、XCI 打包拆分、存档与 Mod 冲突合并、键鼠手柄及崩溃排障。
- [malody](./skills/malody/SKILL.md)：维护 Malody / Malody V 曲库与自制谱创作，涵盖音频四轨分离与波形上升沿定轴、对标实机 Dan/Lv 标尺的 4K 编排校验、预览图与打击音听测验收、`.mcz` 打包以及 iOS SMB 局域网快传。

## 远程操作

- [server-operations](./skills/server-operations/SKILL.md)：维护个人 Linux 服务器的共享部署约定、当前主机与应用清单、跨项目架构变更、服务器重建及文档同步；项目细节留在各自 docs。
- [windows-ssh](./skills/windows-ssh/SKILL.md)：通过 SSH 安全连接、检查和操作远程 Windows 电脑，并处理 OpenSSH、文件传输、编码和命令转义问题。
