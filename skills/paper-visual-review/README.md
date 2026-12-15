# Paper Visual Review V4 Candidate

使用 Codex 当前模型完整阅读论文 PDF，生成中文图文精读 Markdown 和离线 HTML。V4 在 V3 的 16 项设计上加入强参考选读、递归知识解释、具体状态演示、分章修订、有效视觉角色和最终内容哈希绑定。CLI 管理文件与状态，不自行调用模型，不需要额外模型 API。

## 使用

```text
使用 $paper-visual-review，阅读 D:/Papers/a.pdf，输出到 D:/论文精读。使用默认 read 模式。
```

```text
使用 $paper-visual-review，以 derive 模式阅读 D:/Papers/a.pdf，输出到 D:/论文精读。逐步解释全部实质公式的推导。
```

```text
使用 $paper-visual-review，以 review 模式审查 D:/Papers/a.pdf，输出到 D:/论文审查。
```

```text
使用 $paper-visual-review，批量阅读 D:/Papers，递归子目录，输出到 D:/论文精读。继续已有任务并重试失败，使用有效缓存，保护手改报告。
```

```text
使用 $paper-visual-review，继续 D:/论文精读 的未完成任务。我已手改 Markdown，请保留正文并从现稿重建 HTML。
```

read 是高中知识起点的完整解释，derive 增加推导，review 单独审查。新任务 standard 映射 read，deep 映射 derive 并提示；新 quick 会报错。无输入无模式继续任务时保留旧 V1/V2/V3 的模式、profile 与路径。旧稿不会被自动改写成 V4。

## V4 工作流

read / derive 先读 `references/v4/INDEX.md` 和四份协议；每章再读取匹配正例正文并实际打开其 PNG。CLI 顺序为 `prepare → teaching-plan → plan/register-asset → 分章草稿与修订 → teaching-review → commit → validate/status`。视觉计划继续采用兼容的 schema 3，V4 教学计划与复核使用 schema 4。正文、两种计划和实际图片任一改变都会使复核过期。

只有同作者自检时成果状态为 `candidate_ready`；独立读者复核才可正常完成。`human_review_status` 默认 pending，不能自动写 accepted。

## 安装

Python 3.11，依赖见 requirements.txt。整个 paper-visual-review 文件夹放入用户的 Codex skills 目录。更新前完整备份旧目录到 skills 目录之外。当前交付是隔离目录中的 V4 候选，未覆盖全局安装；需用户确认局部试读后再安装或执行整文回归。

```powershell
python -m pip install -r "PATH/paper-visual-review/requirements.txt"
python "PATH/paper-visual-review/scripts/paper_review.py" --help
```

新聊天使用 `$paper-visual-review`。自有程序沿用 AGPL-3.0-or-later，第三方许可见 [开源调研](references/open-source-research.md)。图片教学图可选 Pillow/Matplotlib、MATLAB 或可用的图像工具；基础解析与渲染用 PyMuPDF、markdown-it-py 和 latex2mathml。生成器按任务选择，无额外图像服务硬依赖。

## 输出和恢复

每篇包含带模式与配置指纹的 MD、HTML。整个输出根目录只有一个平铺 assets 文件夹。索引链接各篇报告。私有 .paper-review 保存全文缓存、作业状态、视觉计划、图片字节缓存与生成依据、证据和详细 QA。不要删除该目录后期待继续利用全部缓存。

HTML 按 MD 正文顺序纵向显示，公式转换为内嵌 MathML，无 CDN。ZIP 导出可离线阅读的报告、索引和所引用图片，不包含源 PDF、解析缓存、本地源路径或生成器私有代码。源文件安装包与论文报告包分开交付。

相同 PDF 内容共用解析缓存；模式与内容配置分离作业，read/derive/review 可并存。内容配置更新创建新作业，渲染变化可重建 HTML。手动修改的报告有哈希保护。缺失图片先从已校验字节缓存恢复，原文裁剪可从匹配原 PDF 重建；不会自动执行任意生成器源码。无法安全恢复则进入待处理队列。

## 开发与验收

[接口与状态](references/batch-workflow.md) 说明 prepare → plan → register-asset → commit 流程；[验收](references/quality-checklist.md) 说明真实阅读与程序检查的区别。产品详规在 [V3 specs](references/v3/01_decisions.md)。

```powershell
python -m unittest discover -s "PATH/paper-visual-review/scripts" -p "tests*.py" -v
python "PATH/paper-visual-review/examples/minimal_demo.py" --output "D:/temp/new-demo-directory"
```

测试示例生成合成 PDF，验证工作流，不能代替真实论文的理解验收。真实报告、截图和实测结果随交付另附。

## 限制

科学理解、术语解释与图片是否真正帮助理解仍需模型阅读和人工复核，程序不能由一个通过标记证明科学正确。扫描件需要另备 OCR 后端；基础后端会记录限制。复杂 LaTeX 宏需检查。仅支持单输出目录串行写入，concurrency 固定 1。Obsidian、Typora、MarkText、WPS 内部显示及其他操作系统未在本次环境验收。不会自动重跑作者的论文实验。
