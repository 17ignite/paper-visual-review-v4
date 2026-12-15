# 证据记录

每项主张记录 claim、pdf_page、source_label、source_type、checked。来源类别可为 author_statement、experimental_evidence、author_speculation、ai_inference、hypothesis。页码使用 PDF 物理页，从 1 开始。正文同时提供可追溯定位。图像来源由 crop 自动记入资产清单，含完整输入哈希、bbox、物理页、来源标签与图片哈希。

全文阅读包括附录和可获得参考文献页。未获得补充证明须披露。扫描或提取错误时不能声明完整理解。核查重要数字的单位、条件、基线、方向与表格行列，曲线说明坐标、误差和适用范围。

qa.json 的 checks 区分 scientific、figures、visual_desktop、visual_narrow。只有实际做过且通过时才为 true。limitations 记录未完成核查和资料限制。科学内容核查由当前模型完成，自动脚本只检查结构和可追溯字段。

## V3

全部实质性正文图表登记source_inventory，核心公式登记formula_inventory，伪代码存在时实际裁切。资产记录plan_id、subtype、依据、生成器、尺寸、哈希、来源及bbox。教学假设与原文数据明确区分，主张定位不得套用错误文档页码。具体规则见v3/05_visual_and_sources.md。
