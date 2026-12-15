# V4 接口与状态

SCRIPT 指 scripts/paper_review.py。路径加引号。CLI 不调用模型。新作业 profile=4；旧 V1/V2/V3 无参续跑保持原 profile。prepare 后必须先建立 V4 教学计划，再沿用 V3 视觉计划和登记，分章写作/修订，最后保存绑定最终内容的教学复核。

```powershell
python SCRIPT prepare --input "D:/Papers/a.pdf" "D:/Papers/b.pdf" --output "D:/论文精读" --mode read
python SCRIPT prepare --input "D:/Papers" --output "D:/论文精读" --recursive
python SCRIPT prepare --config "batch_config.json"
python SCRIPT prepare --output "D:/论文精读"
python SCRIPT status --output "D:/论文精读"
```

配置见 assets/v3/batch_config.v3.example.json。input_paths 文件或目录数组，output_dir 输出根目录，mode 默认 read，recursive 默认 false；resume、retry_failed、html 默认 true，force、zip 默认 false。concurrency 固定 1，dpi 默认 110，research_context 可指定 UTF-8 背景文件。CLI 显式参数覆盖 JSON，不支持的键和值报错。force 必须指定 paper，避免误重算整个目录。

无输入无模式继续全部已有作业，保留旧版模式；新输入默认 read。standard/deep 新任务映射 read/derive，quick 新任务拒绝。同一 paper_id 可有多个模式及配置作业；状态显示 job_id，有歧义时必须用 --job 精确选择。

## 教学计划和图片登记

```powershell
python SCRIPT teaching-plan --output "D:/论文精读" --paper ID --mode read --plan "teaching-plan.json"
python SCRIPT plan --output "D:/论文精读" --paper ID --mode read --plan "visual-plan.json"
python SCRIPT register-asset --output "D:/论文精读" --paper ID --mode read --plan-id V001 --file "diagram.png" --metadata "V001.metadata.json"
python SCRIPT teaching-review --output "D:/论文精读" --paper ID --mode read --markdown "draft.md" --review "teaching-review.json"
```

教学计划 schema=4，绑定 paper/job/source；概念定义位置和依赖必须可回查，核心单元写实际初态、操作、中间态、输出、原因、正例选读和应用题类型。视觉计划仍用 schema=3 兼容结构，但 V4 图需额外写 `visual_role`、`question_answered`、`observable_content`，并与教学计划同 ID。保存新计划或换图会使旧教学复核过期。

完整阅读缓存及 PDF 页面，使用 assets/v3 的模板制定知识依赖、原图表及公式清单、机制和视觉计划。示例模板的 example_only 必须保留，复制后填写成真实计划才删除。所有 ID 唯一；visuals 的 source_ids 和 visual_ids 指向实际清单项目。所有必需图要真实生成、检查、正文引用并 verified。不适用项保留解释原因。

```powershell
python SCRIPT plan --output "D:/论文精读" --paper ID --mode read --plan "visual_plan.json"
python SCRIPT register-asset --output "D:/论文精读" --paper ID --mode read --plan-id V001 --file "diagram.png" --metadata "V001.metadata.json"
```

register-asset 校验 PNG/GIF 解码、来源、裁剪区域和尺寸，保存到 assets/{paper_id}__{plan_id}__{hash16}.png，并返回实际记录。用返回 asset_path 写正文，不自行猜文件名。元数据含 kind、subtype、basis、generator、source_label，原图还需 source_document、source_sha256、pdf_page、bbox。教学图 bbox 为 null。可提供 generator_code、generator_params、random_seed、tool_versions，私有缓存保存这些信息，导出排除。生成器不会被自动执行。

登记后计划状态为 registered；实际检查图片后更新为 verified 并再次执行 plan。GIF 需同时正文引用 static_backup PNG。教学图明确标示教学示意或计算来源，不能冒充作者数据。

## 提交和验证

```powershell
python SCRIPT commit --output "D:/论文精读" --paper ID --mode read --markdown "draft.md" --evidence "evidence.json" --qa "qa.json" --title "中文题名" --year 2026
python SCRIPT validate --output "D:/论文精读"
python SCRIPT render --output "D:/论文精读" --paper ID --mode read
python SCRIPT package --output "D:/论文精读" --destination "D:/论文精读.zip"
```

evidence 必须列出全文实际阅读页码和带页码的核心主张，assets 使用登记返回记录。profile 4 的 `--qa` 必须与已保存的 schema 4 teaching-review 完全一致。它绑定 draft、教学计划、视觉计划和图片 SHA，保存逐字 evidence、实际视觉观察、应用题、事实复核、阻碍与修订历史。同作者自检只产生 `candidate_ready`；独立复核才可进入正常 completed 状态。schema 3 继续供旧作业使用。不得把未检查改成通过，也不得用 limitations 放行核心缺失。

不同模式独立保存。提交变化产生修订，旧稿保留。手改 MD 不会被覆盖；render 从当前 MD 重建 HTML。validate 校验结构、相对资源、来源、解码、计划覆盖，不能判断教学是否真正易懂。

## 缓存及迁移

解析器版本、内容版本、渲染器版本分别控制缓存。原文 SHA 相同复用解析；read/derive/review 共存。旧 manifest 增量迁移保留未知字段及旧路径，迁移前保存旧快照。缺图优先恢复缓存原字节；原文截图在源 PDF 身份一致时重裁；其他图片无法恢复时重新排队。不要为恢复执行未知代码。导出的 ZIP 不含私有缓存，适合离线阅读，不承担断点续跑。

单目录仅运行一个写入进程；不要同时向同一 manifest 写入。
