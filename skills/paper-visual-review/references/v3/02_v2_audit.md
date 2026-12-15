# V2 源码静态诊断与改造定位

依据附件 `baseline/paper-visual-review-v2.zip`（18 个文件，源 `scripts/paper_review.py` VERSION=2.0.0、REPORT_PROFILE_VERSION=2、PARSER_VERSION=1、RENDERER_VERSION=2.1），以及两个 Xavier HTML 和 Virgo 图文 ZIP 检查。这里是静态定位，不代表执行测试。

| 位置（相对原 Skill 根目录） | 实际现状 | V3 动作 |
|---|---|---|
| `SKILL.md` | quick/standard/deep，默认 standard；全文核验和共享 assets 已有 | 修改入口、教学目标、任务阶段、模式与完成条件 |
| `references/analysis-guide.md` | 旧章节、固定讲解块、可选教学图、篇幅参考 | 换成九职责、依赖图谱、分级术语、逐机制讲解、无硬字数 |
| `assets/report_template.md` | 无前置知识；实验与结果分离；创新不足、科研启发强制 | 新 read 模板，按实验就近展示，审稿独立 |
| `scripts/paper_review.py::heading_role/profile_content` | 允许图片 OR 两个列表要点 OR 表格；固定旧角色与 soft 字数警告 | V3 专用角色与检查，旧版本分支保留；视觉覆盖不能由列表替代 |
| `prepare/DEFAULTS/cli` | 默认 standard；枚举 quick/standard/deep；按 PDF 哈希去重；模式、背景及指南影响配置指纹 | 新模式、旧别名和迁移，模式隔离，指纹纳入新规范/图计划策略 |
| `crop_bytes/crop/source_path` | 裁剪主 PDF、拒绝 >94% 页面积；记录 bbox、哈希 | 保留保护；增加文档 ID 及公式、算法、局部截图类别；支持补充来源真实恢复 |
| `document_registry/validate_document_location/check_report` | 核验补充文档身份、路径、哈希、图像归属；已有 kind=original/cropped/explanatory | 保持原字段兼容，新增视觉子类型和计划覆盖、文件可解码性、实际引用 |
| `commit` | 检查全页清单、主张定位；V2 content_review 五布尔必为真；科学/图/视觉检查受限可标 limited | 新 QA 契约，具体问题记录，审核阶段区分硬错误和受限；保持旧版本验证 |
| `render` / `assets/style.css` | 自动将机制/比较章节首图移入双栏并改变位置；MathML 离线；可打开原图 | V3 禁止自动搬图；保留公式转换和导航；响应式、原图足宽 |
| `recover_assets/render_row/package` | 恢复裁剪、重建 HTML、导出当前报告资源；无通用教学图恢复阶段 | 教学图缓存、重建/重排队；review 独立导出；检查迁移后可读 |
| `scripts/tests_engine.py` / `examples/minimal_demo.py` | 含旧布局/模式、锁、去重、缺图、续跑、迁移、补充来源等回归测试 | 保留兼容用例；新增 V3 教学覆盖失败用例和真实端到端样例 |
| `README.md`, `agents/openai.yaml`, `batch_config.example.json`, `references/batch-workflow.md` | 旧模式和 CLI 契约 | 完整同步文档、例子及安装更新说明 |

## 真实样例检查

- Xavier 标准 HTML：10 个 img 引用，均为原文/补充图；深度 HTML：9 个 img 引用，同样无自制教学图。两份 HTML 都没有 MathML 标签，不能据此判断原论文是否有公式；未提供匹配 assets，无法核实实际显示。其正文结构、图号页码定位、实验输入数据、离线布局值得保留。
- 两份 Xavier 报告按“概览—背景—缺口—整体架构—机制—实验—结果—创新不足—启发”组织；缺少独立前置知识微课程。像“食物闭包检查材料能否被逐步构建……”的句子先后涉及多个概念，需要先解释食物、闭包、催化规则。
- Virgo 精读 ZIP 含 1 MD、9 PNG（3 原图、6 教学图）；利用原反应式绘制聚合、路径阻断、阈值、供料等概念图，图文紧邻，值得学习。原文的图解简明，但 Figure 1 的特征向量、K 定义、方程的所有符号及实际数值关系还需展开。不要把样例当作完全通过 V3 的黄金答案。

## 设计边界

原引擎本身不生成科学分析，由 Codex 模型负责。V3 不应把全文理解、自动图片生成或科学准确性伪装成 Python 已自动实现；程序验收负责可确定的结构、路径、资源、记录及覆盖关系，模型负责理解、证据及科学判断。
