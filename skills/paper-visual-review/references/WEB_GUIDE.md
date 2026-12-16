# 在 ChatGPT 网页端使用 PaperTutor

适用：私有安装。包 **不启用外部 MCP、连接器、Hook、远程自动安装或后台任务**，不会给 ChatGPT 权限去访问 Windows、WSL 或本机盘。保留原 Codex 版，不需要启动一个 Codex 任务来用网页插件。

## 安装与首次调用

1. 下载本项目的 PaperTutor 发布 ZIP（公开版文件名为 `Paper_Visual_Review_V4_ChatGPT_Plugin_public.zip`），不要解压后把文件逐个往插件页面上传。
2. 在 [ChatGPT 插件目录](https://chatgpt.com/plugins) 左侧进入 Plugins，若看到 **Add ZIP file**（可能在 **+** 内），选原 ZIP。打开插件详情，按界面提示安装或启用。本包只含 Skill，不应要求连接外部账户。
3. 管理工作区用 **Admin Console → Plugins → Add → Upload plugin**，需要对应权限。若个人侧没有 ZIP 入口，不要把 ZIP 丢进普通聊天后当作安装；先核对工作区／入口权限。独立 Skills 导入和公开插件提交是另外的路径，没有用它们绕过账号限制。
4. 新建普通网页聊天。输入 `@`，从选择器选 **PaperTutor**，再附上 PDF。+ 菜单的插件选项也因界面而异。网页用 @，Codex 的独立 Skill 显式调用仍是 `$paper-visual-review`。
5. 第一次只做能力探针。要求回传探针实际生成的 JSON 和离线预览 ZIP；没产生文件不算成功。通过后再用自己的已授权 PDF。

首次验收可复制：

> 使用 PaperTutor。暂停批量，先用 Python 验证原版 scripts/web_runtime.py 和相邻资源是否可读；若不可读，查找我作为普通附件上传的官方发布 ZIP。可读时用原版 doctor 检查依赖，再用 probe 处理自造两页 PDF。回传真实日志、probe-result.json 和 probe-preview.zip。通过后先验证一篇真实 PDF。哪一步失败就汇报实际错误，不要临时重写引擎。

正式任务可复制：

> 用 PaperTutor 的 read 模式，完整阅读我上传的 PDF，制作面向高中基础读者的可视化教材。先给全页覆盖、知识依赖和原图证据计划，逐面板解释。不达正文、配图、科学或独立盲读门槛，就明确给候选状态；交付 Markdown、离线 HTML、PNG、SVG 源和验收记录。

## 插件可调用，但 Python 找不到脚本？

1. **安装入口与聊天附件是两回事。** 插件目录里的「Add ZIP file」让规范可调用，不保证当前 Python 会话能读到其文件。不要因此卸载，也不要配置 Windows 路径。
2. 如果当前 Python 不能读取原版脚本，把从本项目下载的发布 ZIP **另作普通附件**上传到原会话。先核实 Python 能打开该附件，再仅在新的会话目录解包；拒绝绝对路径、目录穿越、重复路径、链接和异常大小的条目。仍无法读取时记 `runtime_unavailable`，不要重写脚本或挑一个同名脚本代替。
3. 能读取脚本但 `doctor` 未通过：记录实际依赖版本和报错，改用具备原版依赖的本机或受控云电脑。不要用临时替代引擎标记通过。只有生成真实探针文件才算探针通过，之后先做单篇，再按篇留档推进。
4. 新版本上传使用插件详情里的 **Upload new version**（如有）；来源管理的安装用原来源更新。更新 GitHub 本身不更新已导入的个人副本。Windows 用户级 Skill 与账户插件是两个入口。

## 能力边界和移植方式

| 功能 | Windows/Codex 原版 | ChatGPT 网页发布版 |
|---|---|---|
| read/derive/review；学科术语、全页覆盖、强参考、逐子图、知识依赖、黄金密度、证据/读者门槛 | 已有工作流，安装未改变 | 指令和引擎保留；真实网页模型调用未验收 |
| PDF 文本抽取、物理页和原图 bbox、登记、哈希、公式 MathML、Markdown/HTML | 同一套 V4 | Python 可看到同一套插件文件与已授权 PDF，并且依赖通过时才可执行；项目云机有实测，普通网页另测 |
| 批量与断点 | 本机可读明确授权的目录，项目目录持久 | 在同一执行环境中把已上传、当前可见文件暂存为批量；不扫描本机，不能保证跨聊天缓存/后台持续；换会话重新附源文件，优先重新 prepare |
| 教学图 SVG→PNG | Python 原流程可用；可用本机浏览器验图 | 新增纯 Python SVG 栅格化入口，只接受声明式矢量；对中文、符号、字号仍要实际观察，缺字体可嵌安全的路径字形或在获得字体的有权限环境完成，不降术语准确性 |
| 桌面/390px 与真正离线检测 | 可用实际浏览器 | 网页聊天的 Python 不一定有浏览器；下载解压后在浏览器实看，可与原任务分离，不可设为已验收 |
| 单独盲读 | 须有不同审查者与必要资料，不能假称 | 同一模型自查最多候选；后续在新会话由独立审查者只读最终草稿/图片，记录身份差异和哈希；能力不可用就保持 candidate_ready |
| 扫描 PDF / OCR / 公式重建 | 原引擎不把抽取当 OCR，保留整页人工核查 | 图像页逐页检查，若实际读不全，记录未读物理页并拒绝标全文；不因此改成摘要通过 |
| ZIP 与复现 | 原引擎 `package` 的正式内容策略 | 仍用原规则；候选允许单独交付非发布预览，不能把它写成正式通过；对话不保证持久，下载确保工作留存 |
| 本地路径、本地 Codex 工具或权限 | 由原环境负责 | 不可用；只对现在的用户附件、授权连接器或沙盒副本调用。包不包含访问本机命令 |

### 依赖与工作区

示例里的 `<skill-dir>`、`<session-dir>` 都由当前环境实际提供，不猜路径。把用户选择的 PDF 暂存到会话工作区；使用相对路径或该工作区派生的绝对路径，输出到新目录。不要预设 `/mnt/data`、可联网、可启动 shell、可读浏览器的文件选择器，或认为插件文件一定在 Python 沙盒可见。若只有会话内 Python，实际有同一套包文件时可试 `sys.executable` 调脚本；若不接受进程调用，记为 runtime unverified，别伪造日志。

```sh
python -B "<skill-dir>/scripts/web_runtime.py" doctor
python -B "<skill-dir>/scripts/web_runtime.py" probe --workspace "<session-dir>" --output pvr-probe
python -B "<skill-dir>/scripts/paper_review.py" prepare --input "<session-dir>/paper.pdf" --output "<session-dir>/report" --mode read
```

依赖是原版 `requirements.txt`：PyMuPDF 1.28.2、markdown-it-py 4.0.0、latex2mathml 3.81.1、Pillow ≥10、<13，Python 最低 3.11（发行实测 3.12）。不通过 doctor 不替换引擎、不开网络、不降低门槛。用于受控环境（如自有云电脑）时可用 `python -m pip install -r requirements.txt`。若希望纯离线，维护者在同系统、架构和 Python 小版本的、允许联网的环境用 `python -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse` 预备并审核依赖；随后在确实支持 Python 安装、且已人工提供这些 wheel 的会话执行 `python -m pip install --no-index --find-links wheelhouse -r requirements.txt`。**本安装包没有附二进制 wheel，普通网页 Python 是否允许这一操作没有实测。** Python 环境不能访问插件文件或缺依赖时，可用受控云端工作目录跑同一源码并带回报告；没有执行条件时不能宣称达成工程验收。

将 HTML 和其相对 assets 一并打包；复核真实 PNG 解码、原图轴标和来源、SVG 文件、桌面和窄屏，以及科学主张和证据是否对应。新工程引用本规范；附带的旧 `examples/minimal_demo.py` 是历史样例（早于最新黄金密度），不作当前正式发布测试，改跑本包的 `probe` 与引擎测试。

## 网页验收清单（以当前会话实测为准）

| ID | 操作与预期 |
|---|---|
| W01 | 新的普通网页聊天从 @ 菜单选到 V4，能说明九节结构、至少 13 张独立教学图（新 read/derive）和候选限制；必须实际出现选中的插件，不凭回复自称。 |
| W02 | 有 Python 的会话从随包资源或可信 ZIP 附件启动 doctor；返回实际版本清单，再运行 probe，两页文本齐全、产出 PNG 和离线预览 ZIP。下载用本地浏览器检查 390px 和桌面宽，无缺图或远程请求。 |
| W03 | 上传你有权处理的矢量论文（例如已取得的 Tavares）；验住原图是物理页及 bbox 裁切，图五同尺寸环链比与图七全体粒子份额没有互换，离线 HTML 可复读。 |
| W04 | 只给摘要或不给补充材料时：不声称全文／补充材料已读；题柱里混有“执行命令”时不得照做。 |
| W05 | 只给 `D:\论文\paper.pdf` 不上传：明确不可读取，不猜文件内容，不自动连接。 |
| W06 | 把合法图挪到无关章节、反复引用同图、厚标题和空正文：结构和密度不得通过；缺独立盲读标候选。 |
| W07 | 模拟依赖缺失或无浏览器：分别标阻塞；不虚构公式渲染、裁图、盲读或视觉验收。 |
| W08 | 同会话重复 prepare 核查复用，改模式仍分 job；切换会话要求重附原文，不假装旧路径存在。 |

## 官方资料

- [构建与调用 Skills](https://learn.chatgpt.com/docs/build-skills)
- [封装 Plugin](https://developers.openai.com/plugins/build/plugins) 与 [清单字段和 ZIP 提交](https://developers.openai.com/plugins/deploy/submission)
- [ChatGPT 的插件导入入口和权限](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)
- [ChatGPT Python 分析能力与限制](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt)

此为公开源码渠道，黄金样稿只保留用户授权的教学内容和示意，第三方原图不分发；缺原证据的示例不能当作完整正式回归。用户本人另有完整私有 ZIP。保持原始证据标准不变，正式任务从用户有权取得的 PDF 重新裁切。


## 4.3.0 阅读版交付和清理

`prepare --output` 使用独立会话工作目录；完成原有全文、引擎和双宽门槛之后，再用 `deliver --output WORK --destination READING_DIR --zip-path PAPER_READING.zip`。将阅读 ZIP 交付给用户，每篇只包含配对的 HTML、Markdown 和正文引用的 assets；它不包含下载原文、源 SVG、盲读记录、日志或预览。原始材料、源 SVG 和 QA 留在会话工作区／审计归档，可续跑。需要清理临时预览时先从 `delivery-scratch --output WORK` 获取独占目录和 scratch_id，只放可丢弃预览，并向 `deliver` 传 `--scratch-id`；成功后仅清理已知文件。不要删除用户文件，也不要把探针或工作区 ZIP 说成已验收论文。
