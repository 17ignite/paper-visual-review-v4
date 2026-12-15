# Paper Visual Review V4
已经改名为PaperTutor！
把完整学术 PDF 做成中文图文教材，支持全文精读、公式推导和独立审稿；报告有原图证据、教学图、物理页溯源、Markdown 和离线 HTML。核心 Python 引擎与已验收 Codex 版同源。先修、机制、逐图、字数与图数、独立盲读门槛均未降低。

- **黄金样稿：** [非生物磷脂代谢网络精读 · 公开静态版](skills/paper-visual-review/references/v4/examples/golden/user-approved-fracassi-20261215.htm)。GitHub 源码视图不执行 HTML，下载文件再离线打开。本版保留教学正文和 20 个 SVG 教学节点，检索图和论文原图裁切不随公开仓库再分发；说明和出处仍在原位置。原始导出的脚本、会话元数据、验证码截图均不入库。
- **ChatGPT 网页：** 在具备 Add ZIP file 入口的账号导入 `dist/Paper_Visual_Review_V4_ChatGPT_Plugin_public.zip`，新开聊天用 @ 选择插件。是否允许 ZIP 导入及是否可从网页 Python 访问随包脚本须在本人账号验收。
- **Codex：** 可单独安装 `skills/paper-visual-review`，用 `$paper-visual-review`；已有用户级安装无需覆盖。使用公共包时，示例缺的原图从有权处理的 PDF 重新裁切。
- **安装和 8 项网页验收：** [网页兼容说明](skills/paper-visual-review/references/WEB_GUIDE.md)。核心验证不能代替网页端验收。
- **版本管理：** `skills/paper-visual-review` 是源码；`plugin.json` 和兼容清单是发布层。用 `python tools/package_public.py` 从当前树生成公开 ZIP，便于 CI/版本更新。不提交原始私有 ZIP 或会话缓存。
- **示意与许可：** 根目录 LICENSE 为现有代码许可文本；它不授予第三方论文、图片或商标的再分发权。
