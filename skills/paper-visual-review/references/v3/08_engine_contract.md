# V3 工程契约与 V4 兼容补充

V4 已在同一引擎上增加 profile=4、`scripts/v4.py`、`teaching-plan`、`teaching-review`、`.paper-review/teaching_plans/` 和 `.paper-review/teaching_reviews/`。V3 视觉计划仍保留 schema=3，并以扩展字段和同 ID 与 V4 教学计划关联。commit 在写正式文件前校验最终 UTF-8 正文、两种计划和实际图片 SHA；任一改变使复核过期。schema 3 QA 只按旧 profile 分流，不能验收 V4。程序只证明结构绑定，不生成肯定语义文本，也不伪造独立模型身份。

## 1. 最小增量架构

保留 V2 PyMuPDF + markdown-it-py + latex2mathml、本地确定性脚本和当前 Codex 模型的分工。不要引入独立 LLM API、数据库、网络服务或复杂前端。允许把新逻辑拆为 `scripts/visual_assets.py`、`scripts/profile_v3.py` 等小模块。原 `LICENSE` 保留。V3 版本、profile=3 与 renderer 版本独立升级；只有实际改变解析契约才升级 parser 版本，避免失去有效全文缓存。

`SKILL.md` 描述调用顺序，references 保存细化规范，templates 保存示例，脚本负责状态、资源、验证和渲染。计划和教学内容由模型产生。模型不能把计划当结果，也不能通过伪造 QA 状态跳过审查。

## 2. CLI 和配置

保留 V2 `prepare/crop/commit/fail/render/validate/status/package` 接口；新 `--mode read|derive|review` 默认 read，旧别名/旧任务见 modes。建议新增 `plan`（保存和校验教学计划）与 `register-asset`（安全注册教学图或补充文档裁切），或提供等价明确可执行接口。若实际实现参数有差异，更新全部示例和测试并说明。示例（拟定）：

```powershell
python scripts/paper_review.py prepare --input "D:/论文/a.pdf" --output "D:/精读" --mode read
python scripts/paper_review.py plan --output "D:/精读" --paper ID --plan "visual_plan.json"
python scripts/paper_review.py crop --output "D:/精读" --paper ID --page 7 --bbox 60 90 520 420 --label fig01 --source-label "Figure 1" --dpi 240
python scripts/paper_review.py register-asset --output "D:/精读" --paper ID --plan-id V002 --file "work/concept.png" --metadata "asset_metadata.json"
python scripts/paper_review.py commit --output "D:/精读" --paper ID --mode read --markdown "draft.md" --evidence "evidence.json" --qa "qa.json"
python scripts/paper_review.py validate --output "D:/精读"
python scripts/paper_review.py package --output "D:/精读" --zip-path "D:/导出/精读.zip"
```

上面的 bbox 仅演示接口，实际裁切前必须按页面检查确定坐标。`--paper` 仍为输入 PDF 内容 ID。多模式时 `--mode` 或等价 variant selector 必须能无歧义选择活动任务；单一活动任务可保留旧调用。批量 `prepare`、输出目录续跑、递归、重试、force 单篇目标、配置优先级、串行锁等行为保留。拒绝未知配置和不支持的模式。新阶段至少记录 plan/figures/review/qa/commit 中的失败与原因。

## 3. 版本、任务和迁移

V2 当前 `manifest.papers` 以完整 SHA-256 去重，对一个 PDF 只保留当前成果及旧文件。V3 需增加模式维度，例如保留 paper 为源文档记录，在其下添加 `variants` 或独立 `jobs`，任务键为 paper_id + canonical_mode + profile + 配置/修订指纹。旧 row 映射为 legacy variant；明确区分源身份和生成任务身份。原文解析缓存按原 PDF 哈希/解析后端/参数复用，不因模式而重复解析。不同模式/背景/写作规范/资源计划规则产生独立指纹，HTML renderer 更新仅重渲染。

迁移必须原子、可重复、保留旧记录及旧路径，不改手工 MD，不自动把旧 standard/deep/quick 升级为 V3，不自动为所有旧论文重生成。只对明确新任务或单篇升级使用 V3。旧 profile 使用旧结构验证规则；新 profile 不能因为路径相同而误用 V2 规则。报告版本改变、模式改变和配置变化保持旧文件可读；索引标明模式、profile、状态及限制。旧单篇 force 保护、pending journal、进程锁、异常恢复行为保留。

## 4. 计划、资产与证据

内部目录 `.paper-review/visual_plans/`、`qa/`、`evidence/`、`cache/`，按任务/版本分别记录。计划结构见模板：`concepts`、`source_inventory`、`formula_inventory`、`mechanisms`、`visuals`。每项具有稳定 ID 和具体解释位置，必要项关联资源或逐项例外，修改计划记录原因，不能为了通过 QA 删除未做项。

保留旧 evidence 字段：`full_text_reviewed`、`pages_reviewed`、`claims`、`assets`、`supplementary_documents`、`source_document/source_sha256/pdf_page/source_label`。新资产继续使用旧 `kind`（original/cropped/explanatory）作为兼容大类，新增 `subtype`（original_figure/original_table/original_formula/original_algorithm/source_detail/concept/mechanism/math/architecture/comparison/animation）、`plan_id`、`generator`、`basis`、`width`、`height`、`parent_asset`（适用）、`sha256`。真实来源 bbox 保持不可篡改，教学图 bbox=null，不冒充原图；依据若有论文页必须真实定位。补充文档单独 ID/完整哈希/页码及可用本地源，不能从主 PDF 恢复补充裁切。

注册程序实际解码 PNG/GIF、检查非空、获取尺寸、计算字节哈希，检测归属/路径穿越/冲突，安全复制到共享 `assets/`。图片引用需出现在对应正文位置（可用章节+标题/稳定标识关联）；不能只注册不引用。命名含 paper_id 和内容哈希，不允许修改已有不同哈希文件。对源图及教学图分别计唯一图数，原图的细节裁切、同文件重复及动画静态备份不得用来凑教学图计数。程序可给数量偏差警告，实际覆盖与例外必须审查。

教学图生成代码、参数、随机种子（适用）、输入依赖和工具版本留内部缓存；缺失时尝试用已知原字节恢复，只有安全可复现且经过检查的生成脚本可重绘。重绘产生不同哈希不得覆盖旧图，重新登记并生成新修订/修复引用。不能恢复则重新排队，不误报完成。禁止自动清理共享 assets。

## 5. V3 profile 与 QA gate

九职责为概览/前置知识/背景/缺口/整体路线/机制/实验与结果（含理论或综述等价职责）/贡献/总结。连续编号；机制和实验可重复，章节合并与特殊论文需明确理由。不要用旧“每章两个 H3/某字数”替代教学质量。review 使用独立 profile。Markdown 语法解析要识别代码块，避免把代码中标题和图片当正文；模板中的占位内容不能提交。

硬失败：缺少必要章节、原文主张无法定位、假/空图片、资产越界/哈希不符、图片缺失、未解释核心机制、缺核心原图且无可核实替代理由、关键公式/图表无实际解释、必要教学计划未完成、伪造数据、未读全文却声明完成。程序检查可确定的覆盖、结构与文件，模型判断教学和科学内容。应在 commit 前尽量自动拒绝结构/资源硬错误；语义硬缺陷由 QA 明确记录并拒绝通过。合理不适用（无原图/无伪代码）不是失败；未做的必要检查、补充未取得等披露并按严重度标有限完成或失败。

V3 QA 参考模板，至少检查术语依赖、背景、机制、图片覆盖、原文展示、公式、逐图、可理解性、科学核验、MD/HTML 一致和离线视觉。每项给实际检查问题、原文/正文定位、结果、修订；理解问题至少覆盖该篇核心机制、术语、数学、图表及研究目的，不是泛用勾选。所有必要项通过且无限制才 completed。可区分 `not_applicable`（理由）和 `not_checked`（限制）；不能把后者当通过。结构性缺失不允许仅用限制放行。保持 V1/V2 QA 验证兼容。

## 6. HTML 和输出

Markdown 是唯一正文；支持标准标题、表格、引用段、代码、相对图片及基础 LaTeX。保留 HTML 无活动脚本、内嵌 CSS、离线 MathML、目录唯一锚点、点击图片查看原尺寸。V3 不自动把首图搬到左栏、文字搬到右栏；保留原始 Markdown 顺序。宽图全正文宽度，窄屏单列，宽表可滚动不遮挡，公式复杂时保留可核对截图。GIF 可直接引用，静态替代图与文字也要存在。若浏览器 MathML 不支持，说明兼容范围或使用经过验证的本地 fallback，不依赖 CDN。原 V2 HTML 的复渲染保持旧 profile 或明确选择新版布局。

```text
指定输出目录/
  2016__Virgo__ID__read.md
  2016__Virgo__ID__read.html
  2016__Virgo__ID__review.md  # 仅明确要求时生成
  2016__Virgo__ID__review.html
  assets/                    # 所有论文共享，平铺
  论文索引.md / 论文索引.html
  .paper-review/             # 内部任务、来源、缓存及 QA
```

文件名示意；保留原稳定命名与保护行为。默认 MD+HTML（尊重明确 --no-html）；ZIP 按用户请求或配置生成，保留必要的可移植清单、QA/证据，可选择精简读者包，排除本地绝对路径、原 PDF、解析缓存、无关图片及未提交草稿。读者 ZIP 不需要模型缓存。检查在新路径解压后全部引用可用。不得无声覆盖已有 ZIP。
