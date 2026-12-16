# PaperTutor · 把论文读成看得懂的教材

上传一篇原始 PDF。PaperTutor 从读懂论文所需的先修知识讲起，用教学图解释机制，再回到论文原图：实验为什么这么做、图该怎么看、数据能支持什么、还有什么不能下结论。**不是只读摘要，也不把作者的推测当成实验证据。**

[下载 ChatGPT 安装 ZIP](https://github.com/17ignite/paper-visual-review-v4/raw/refs/heads/main/dist/Paper_Visual_Review_V4_ChatGPT_Plugin_public.zip) · [网页安装和排障](skills/paper-visual-review/references/WEB_GUIDE.md) · [黄金样稿（HTML）](skills/paper-visual-review/references/v4/examples/golden/user-approved-fracassi-20261215.htm)

## 先看一个真实案例

**膜材料不断变化时，人工细胞的膜怎么形成，又怎么发生重塑？**

![磷脂双分子层：蓝色头部朝向两边水相，疏水尾部聚集在中间](docs/golden/lipid-bilayer.svg)

*节选自黄金样稿的先修课。这是教学示意图，不是论文原图。*

蓝色圆点是磷脂的亲水头部，褐色线条是疏水尾部。两排分子把头部朝向两侧的水相、尾部聚在中间，形成双分子层。有了这张结构图，再追踪化学反应如何生成或消耗膜材料。读实验结果时，还要分清：**一群囊泡不断出现、消失或改变，与同一个囊泡持续维持，并不是同一个结论。**

这个片段取自用户认可的[完整黄金样稿](skills/paper-visual-review/references/v4/examples/golden/user-approved-fracassi-20261215.htm)，基于 [Fracassi 等人的 2024 年 ChemRxiv 预印本](https://doi.org/10.26434/chemrxiv-2024-x7rkm)。公开静态版保留正文和 20 幅 SVG 教学示意，第三方检索图片和论文原图不随仓库分发。下载 HTML 后在浏览器打开可看排版；GitHub 的文件页展示的是源码。

## 用途和交付

| 模式 | 适合什么时候用 | 交付 |
| --- | --- | --- |
| `read` 全文精读 | 首次读陌生领域的论文 | 先修、机制、逐图和实验对照；中文 Markdown、离线 HTML、教学图与原图页码 |
| `derive` 深度推导 | 需要复算公式、厘清假设 | 在精读基础上逐步推导，说明符号、代入和适用条件 |
| `review` 独立审稿 | 核查已有解读是否读错论文 | 对原 PDF 核对主张、数值、图/式、因果与遗漏 |

完整精读按黄金密度分章验收，至少 **5,600 个正文汉字、13 张独立教学图**。原图证据和教学重绘分开，标注物理页和图号。没有独立盲读或必要证据时只标候选，不宣称通过。批量按篇执行同一标准；正文、原图、独立盲读门槛不变。既有作业按创建时的门槛保留，新建 read/derive 使用 13 张的新门槛。

## 快速开始

### ChatGPT 网页

1. 下载上面的 ZIP，在 ChatGPT **Plugins → Add ZIP file** 导入（入口和权限按账号而定）。新聊天用 `@` 选 **PaperTutor**。
2. 先跑 `doctor` 和 `probe`。如果插件说明能加载、Python 却找不到 `web_runtime.py`，把**同一个发布 ZIP 再作为普通聊天附件上传**，不用重装。先确认 Python 能读取附件、返回真实的探针 JSON 和预览 ZIP，再验证一篇真实 PDF。
3. 上传你有权处理的论文 PDF。网页不读取电脑磁盘；ZIP 可见性、Python 依赖及原版引擎都以当前会话的实测为准。

> 用 PaperTutor 的 read 模式精读这篇 PDF。从高中基础讲起，逐图说明实验和结论边界。交付中文 Markdown、离线 HTML 和验收记录。先确认原版引擎能跑；缺文件或依赖请报实际错误，不要拿摘要替代。

### Windows / Codex

使用仓库的 `skills/paper-visual-review/` 作为用户级 Skill，用 `$paper-visual-review` 调用；也可以使用 PaperTutor 插件入口。原版脚本和 Windows 使用同一套 V4 门槛。在 Skill 目录运行：

```powershell
python -B scripts/web_runtime.py doctor
python -B scripts/paper_review.py --help
```

更新 GitHub 不会自动更新已导入的个人插件。[官方插件更新说明](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)有 **Upload new version** 的条件和步骤。

## 开发和发布

`skills/paper-visual-review/` 是同源 Skill；`plugin.json` 与 `.codex-plugin/plugin.json` 分别供便携插件和兼容入口读取。从干净检出运行 `python tools/package_public.py` 重建公开 ZIP；不提交私人安装包、论文 PDF 或会话缓存。代码许可见 [LICENSE](LICENSE)，不授予第三方论文、图片或商标的再分发权。

### 干净的日常阅读交付

4.3.0 起，把工作区与阅读目录分开。验收后运行
`python -B scripts/paper_review.py deliver --output WORK --destination READING_DIR`。
每篇目录只含同名 HTML、Markdown 和正文实际引用的 `assets/`。加 `--zip-path PaperTutor_reading.zip` 可在网页端交付同结构的离线阅读包。工作区的原始证据、源 SVG、独立盲读和续跑数据仍保留；验收自建临时预览在交付成功后清理，未知文件、手改文件和旧版本不覆盖。完整选项见 Skill 文档。
