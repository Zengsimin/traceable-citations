# 引用核验与编号同步

将稿件中的每处引用固定到原句和文献记录，审查重复条目，再一起更新正文与文献列表。版本 1.0，管线核心需要 Python 3.9+，无第三方依赖。目标期刊格式建议由 Pandoc citeproc 与案例指定的 CSL 文件渲染。核心工具离线运行，出版元数据与论文支持关系由编辑独立核实。

## 自编调用示例

```bash
python3 scripts/citereg.py examples/manuscript.md examples/library.json examples/plan.json /tmp/citations-demo --mode numeric
```

示例中的作者、标题与出版条目为虚构演示，无真实 DOI。一个手工验明的重复记录会合并，保留首次引用的编号顺序。另有一个无法核实的引用，报告保留原有锚点供编辑处理。输出目录须是未使用的路径。平台安装路径为 `/skills/weekly-skill`。

需要真实样式时用 `--mode pandoc` 生成标准引用语法，再调用目标格式的渲染。以下命令中的样式文件由任务或可信 CSL 来源提供。

```bash
pandoc manuscript.md --citeproc --bibliography references.json --csl requested-style.csl -o revised.docx
pandoc references.bib -f biblatex -t csljson -o library.json
```

Pandoc 能用 CSL 控制正文和书目，也可导出 CSL JSON。通过案例要求确定具体格式与版本，数字模式生成的数字和文献排序不代表某个期刊规范。[Pandoc 引用手册](https://pandoc.org/MANUAL.html#citations)

## 工作文件

| 文件 | 字段说明 |
|---|---|
| `manuscript.md` | 原文工作副本，在被引用的精确句子或从句后放置唯一 `[[cite:anchor-id]]`。其他方括号数字、公式、图表不改动。代码围栏、普通行内代码及常见行内数学表示中的标记不会参与编号。 |
| `library.json` | CSL JSON 记录数组，每项至少有可用的 `id` 及已核实的文献字段。若来自多库，先标记出处并使键唯一。 |
| `plan.json` | `case_id`、`anchors`、可选 `decisions`。每个锚点有 `id`、和正文连续匹配的原文 `claim`、`references`。可另外保留 `original_marker` 和原文位置。 |
| 引文依据 | 每项含 `key`、`status`、`reason`。已核验证据用 `supported`，附材料可回查的 `locator`。原样保留而语义待核用 `retained`。不支持的候选保留待复核。Pandoc 模式可用 `csl_locator` 带如 `p. 42` 的正文定位。 |
| 人工合并 | 每项有 `canonical`、`aliases`、`kind`、`source`、`reason`。同记录用 `same_record`。不同版本需要明确选择时用 `select_version`，保持所选版本元数据。原先指向别名版本的引用必须加 `version_locator_checked:true` 表明确已复核。 |

`report.json` 保存锚点、行号、原句、依据、合并日志、首次出现顺序、未用文献和暂缓项。`references.json` 只包含实际分配了引用的记录，顺序与数字模式一致。Pandoc 和目标 CSL 可另按样式规则排序。

DOI 清理统一常见解析器前缀和大小写。有相同 DOI 且非空主要字段兼容时才自动合并。核验时仍要对照出版者原条目。相同题名只会提示查证，不能自动认定同一文献。遇到不兼容字段、缺关键字段或 DOI 无法核实时保留记录与理由；可以先交付已核实的一部分。稿件中的原数字引用要先映射为锚点，工具不会猜测它是否是原编号。
