# 开源核查与选型

核查日期为 2026-11-25。GitHub API 返回 504/限流后，使用 git 浅克隆读取实际文件和 commit。以下 commit 是本次本地取得的快照，实际运行列在各项说明中。

| 项目及 commit | 许可 | 采用依据和验证范围 |
|---|---|---|
| [allenai/pdffigures2](https://github.com/allenai/pdffigures2/tree/3d7ad46753d4a315cccd1c2bcab398380e88c534) `3d7ad46753d4` | Apache-2.0 | README 的图注、坐标、子图完整性数据模型。Scala/sbt 增加基础部署成本，保留为可选增强，未运行。 |
| [bytedance/deer-flow](https://github.com/bytedance/deer-flow/tree/adba5168847cd0ac77ae97f10d8a36e0229fed3c) `adba5168847c` | MIT | skills/public/academic-paper-review/SKILL.md 仍存在，核查其主张到证据、方法评价结构。借鉴检查维度，未复制提示词。未运行 DeerFlow。 |
| [inhyeoklee/paper2slides-skill](https://github.com/inhyeoklee/paper2slides-skill/tree/c30943902a6459645d894a81a6f3265861bfcb7f) `c30943902a64` | MIT | 已读取 library/src/paper2slides/extractor.py 与 skill/SKILL.md。采用机械处理与 Agent 理解分工。其图像聚类依赖嵌入图，基础版改用人工核查 bbox 的 PyMuPDF 裁剪以覆盖矢量图。未运行该完整项目。 |
| [O0000-code/paper-deck-reveal](https://github.com/O0000-code/paper-deck-reveal/tree/7a3e807e8e31f7f385abe9c59f8fbd19dfca93a4) `7a3e807e8e31` | Apache-2.0 | references/render_qa.md 区分已实现检测与人工科学/视觉门，采用该验收区分。未复用幻灯片运行时，未运行该项目。 |
| [openai/skills](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431) `49f948faa925` | 逐 Skill 许可 | 目录结构参考及本机 skill-creator 的 quick_validate.py 实际运行。根目录无统一 LICENSE，未复制其他 Skill 代码。 |
| [opendatalab/MinerU](https://github.com/opendatalab/MinerU/tree/097de7f63f54722c9b805ee1c9a14a0c5b02e078) `097de7f63f54` | Apache-2.0 加附加条款 | 已读 README 与 LICENSE.md，当前许可有额外商业门槛及在线服务署名条款。重型解析仅列为可选后端，未安装或运行。 |
| [pymupdf/PyMuPDF](https://github.com/pymupdf/PyMuPDF/tree/938f5a4c8cdbe502a09ca95ab6dab624b4abfebe) `938f5a4c8cdb` | AGPL-3.0 / 商业双许可 | 直接依赖本机 1.28.2 的 get_text、get_pixmap、Rect、open，不复制库源码。实际用于真实 PDF 解析、页面渲染与图表裁剪。仓库 HEAD 已向 2.x 发展，本交付锁定实测版本。 |
| [pymupdf/pymupdf4llm](https://github.com/pymupdf/pymupdf4llm/tree/687737251a428c4b5c882481a8815ed086fb4bd7) `687737251a42` | AGPL-3.0 | 当前 README 称包为空壳，4llm 实现已迁入 PyMuPDF 2.x。未将此前 API 假设加入依赖，本次未运行。 |
| [quarto-dev/quarto-cli](https://github.com/quarto-dev/quarto-cli/tree/a63cc8951982120a9951873219daa01b33fac066) `a63cc8951982` | COPYING.md 为 MIT，子组件另有许可 | 采用 Markdown 正文与样式分离的设计。基础版直接用 markdown-it-py 避免安装完整 Quarto，未运行 Quarto。 |
| [wp-a/paper2ppt](https://github.com/wp-a/paper2ppt/tree/bb98ce95ca5942fc6551dddc723cbdfe2d637d59) `bb98ce95ca59` | MIT | 已读 scripts/preflight.py 的能力检测与 SKILL.md 的证据流程。借鉴预检与 provenance 设计，输出格式用 Markdown/HTML，未复用 PPTX 代码，未运行该完整项目。 |

基础运行直接复用 PyMuPDF 1.28.2、markdown-it-py 4.0.0、latex2mathml 3.81.1。前者负责 PDF，后两者分别完成 CommonMark/表格和离线 MathML。没有复制参考项目源码，避免将项目特有目录和运行环境带入 Skill。确定性批次状态管理针对任务包新增实现。

markdown-it-py 使用 MIT，latex2mathml 使用 MIT，均通过已安装 distribution 元数据核查。MathML 由浏览器原生呈现，HTML 无 CDN 或运行脚本。实测 Chromium 中行内和块公式可离线显示。

本 Skill 自有代码选择 AGPL-3.0-or-later，附 LICENSE。该选择用于适配基础 PDF 依赖的发布环境。论文原图版权由原作者/出版方保有，本地验收材料只供本次研究检验，公开分发前另查论文许可。

通用规范已核对 https://agentskills.io/specification 的 name/description 约束。本机 skill-creator 负责 Codex UI 元数据格式和验证。