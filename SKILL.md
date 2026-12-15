---
name: traceable-citations
description: Verify manuscript citations against their actual sources, reconcile duplicate bibliographic records, bind references to specific claims, and synchronize citations and bibliography after editing. Use for citation insertion, renumbering, bibliography deduplication, metadata audit or CSL formatting.
---

# 引用核验与编号同步

按任务指定规范、位置与来源整理可编辑稿及文献表，保留每处匹配、合并与待确认决定。

## 1. 确定输入、规则和来源

- 先读 `/input/case.json`、任务说明、实际稿件、文献库和样式要求。记录原始 `case_id`、指定段落和图表注/附录、引用体例、原有的文献键与编号、原始 `output_contract` 和目标文件。在 `/app/work` 操作，正式稿及 `result.json` 置于 `/app/output`。
- 按真实稿件和现有文献表建立旧引文到记录键的映射。保留原文快照和原有定位信息。识别数字括号与表值、编号、公式符号的差别。只迁移确实是引文的位置。对于批注、脚注、图注、表注和附录，根据任务规定的阅读顺序确定首次出现位置。
- DOI 规范化只是身份线索。任务允许在线核验时，优先查出版者、Crossref、DataCite 或原始论文，核对题名、完整作者、年份、类型、卷期页和版本。只能使用给定材料时明确核验范围，不凭常识编造参考文献。遇到同 DOI 字段冲突、同题异作、预印本与期刊版、翻译题名时记录两份元数据和决定依据。不同版本可能有不同页号或研究结果，逐处复核。

## 2. 将文献挂到实际论断

- 逐句定位需引用的事实、方法来源、数值或他人论断。对一句包含多个事实的复合句，优先拆清支撑关系。保留原文不相关的说法、表格数据和格式。
- 核对每篇引用是否支持确切的论断强度、范围、研究对象和指标。记录来源位置和简明理由。标题相同、摘要在讨论同主题或引用了同一论文，只够提示候选。摘要只支持摘要明确写出的内容，无法看到原文时说明哪些事实无法判断。无法核实的引用位置单独列为待确认；需要保留的原引可标 `retained`，报告其尚未证明语义支持。
- 使用 [指南](README.md) 的 CSL JSON 与锚点协议建立文献库和 `plan.json`。将工作稿中的每个引用点转换为唯一 `[[cite:id]]`，紧随所绑定的原句或从句。记录原文、原有编号及定位，区分一句多引和不同句各自引用。内联公式、代码和未编辑范围不要布置锚点。
- 用 Pandoc 或现有管理工具导出 CSL JSON，保留原始 BibTeX、RIS 或其他文献库。规范要求有专用 CSL 时采用对应版本。仅对经证实的同一记录或版本选择合并，并记追溯位置。不同 DOI 的两种版本不自动合并；如确需采用正式版，重新核实原来依赖预印本的页码、片段与陈述。

## 3. 同步、渲染与验收

- 执行 `python3 /skills/weekly-skill/scripts/citereg.py draft.md library.json plan.json /app/work/citations --mode pandoc`。需要朴素方括号连续编号时可选 `numeric`。工具在稿件顺序确定后一次性重排，保留同 DOI 不兼容元数据、未解析键、引用语义未通过、对不上原句、重复点位和未引用文献的报告。
- 按目标 CSL 样式从 `manuscript.md`、`references.json` 真实渲染正文和列表。对指定 Word、LaTeX、脚注或参考文献管理字段的案例，将核验结果写回预期的可编辑格式，再按要求给实际预览。全文检查图注、脚注与附录，确保引用编号与最终列表一致，页码和组内顺序遵循案例规范。
- 输出前修正未解析和歧义记录。稿件若还缺证据，保留未解决点以及真实原因，并按原有契约报告部分完成。把实际 `case_id`、输出字段、稿件、列表、ID 映射、证据、变更和待确认项写入 `/app/output/result.json` 及所需工件。检查引用的文件实际存在。列表和编号来自同一库快照，不将未引用的来源默默加入参考文献。
