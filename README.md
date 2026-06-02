# docx-paper-writer

把 **Markdown 套进一份既有的 Word 模板（.docx）**，完整保留模板的封面、
页眉页脚、分节、目录域、自定义编号等全部版式，只替换正文内容。

专为「**内容用 Markdown 写、但成品必须严格贴合指定 Word 模板**」的场景
打造，典型如：毕业论文、技术报告、投标书、公文。

> ⚠️ **先说清楚它不是什么**：本工具不"帮你写论文内容"，也不做 AI 润色。
> 它做的是**排版套版式**——把你**已经写好**的 Markdown，精准灌进别人
> 给定的 Word 模板里。核心价值是「保住模板版式」，不是「生成文字」。

本项目同时是一个 [Claude Code / Claude Skill](https://docs.claude.com/en/docs/claude-code/skills)，
放进 `~/.claude/skills/` 即可让 Claude 在遇到「按模板生成 Word」类需求时
自动调用；当然，6 个脚本也可以脱离 Claude 单独当普通 Python 库使用。

## 为什么需要它

学校/单位发下来的论文模板，往往封面、页眉页脚、三级编号、目录域代码都
配置得很精细，**这些版式是硬性要求**。而你更愿意用 Markdown 写正文——
纯文本、好版本管理、专注内容。

问题是常见工具都搞不定「保留模板」这件事：

- **pandoc `md → docx`**：从零生成新文档，模板的封面/页眉/分节/目录域
  统统没有。`--reference-doc` 只能套用样式定义，套不回复杂的版面结构。
- **python-docx 重建**：手动重搭文档时，极易丢失或破坏模板的分节符、
  页眉引用、多级编号（numbering.xml）和目录域（TOC field）。
- **手动复制粘贴**：把 Markdown 渲染结果一段段贴进 Word，格式反复错乱，
  几十页的论文做一次崩溃一次。

## 核心思路：外科手术式区间替换

.docx 本质是一个 ZIP 包，正文在 `word/document.xml` 里，由一连串顶层
段落 / 表格元素组成。本工具的做法是：

1. 把模板**解包**成 XML 目录；
2. **看清** `document.xml` 里每个顶层元素的索引（哪些是封面、声明、目录，
   哪些是"示例正文"）；
3. 只把**示例正文那几段的索引区间**，替换成由 Markdown 生成、且**套用了
   模板自身样式**的新段落；
4. 模板其余部分**一个字节都不动**，再打包回 .docx。

这样模板的封面、页眉、分节、目录域、编号全部 100% 原样保留，相当于在
模板骨架上做精准的"内容移植"。

## 依赖与环境

- **Python 3**（开发时用 [`uv`](https://docs.astral.sh/uv/) 管理，省去手动建虚拟环境）
- **lxml**：解析 / 生成 / 注入 XML
- **defusedxml**：配套的 docx 解包 / 打包脚本需要
- 需要一套 docx 的 **unpack / pack / validate** 脚本（见下文「打包与校验」）
- Windows + 中文内容：命令前加 `PYTHONUTF8=1`，避免中文乱码

用 `uv` 拉临时依赖、不污染环境：

```bash
PYTHONUTF8=1 uv run --with lxml python scripts/probe_body.py ...
```

## 仓库结构

```
docx-paper-writer/
├── SKILL.md                  # 作为 Claude Skill 时的说明（五步流程 + 避坑清单）
├── README.md                 # 本文件
└── scripts/
    ├── probe_body.py         # 探查 document.xml 的 body 顶层元素，定位替换区间
    ├── parse_md.py           # 轻量 Markdown 解析，切成 heading/para/list/code/table
    ├── ooxml_blocks.py       # OOXML 片段生成库（正文段落 / 标题 / 代码框 / 三线表）
    ├── render.py             # 把 block 列表分派到 ooxml_blocks，拼成可注入的 XML
    ├── inject.py             # 按 body 原始索引做区间替换（防索引漂移），原地写回
    └── convert_example.py    # 端到端编排示例，按你的模板改区间即可用
```

各脚本职责单一、可独立 import：

| 脚本 | 作用 |
|------|------|
| `probe_body.py` | 列出每个顶层元素的 `索引 / 类型 / 样式 / 文本预览`，是动手前看清结构的"探照灯" |
| `parse_md.py` | Markdown → 结构化 block 列表；另含 `md_section()` 按标题切片 |
| `ooxml_blocks.py` | 生成贴合中文论文版式的 OOXML 片段（宋体+TNR、小四、1.5 倍行距、三线表等） |
| `render.py` | block → OOXML 的分派胶水层 |
| `inject.py` | 用 rebuild-list 算法做多区间替换，索引绝不漂移 |
| `convert_example.py` | 串起以上全部，是你的改写起点 |

## 五步工作流

### 1. 解包模板

用 docx 的 `unpack.py` 把模板解成目录：

```bash
PYTHONUTF8=1 uv run --with defusedxml python unpack.py "模板.docx" template_unpacked
```

解出后：正文在 `template_unpacked/word/document.xml`，页眉在
`word/headerN.xml`，样式在 `word/styles.xml`。

### 2. 探查结构（最关键的一步）

```bash
PYTHONUTF8=1 uv run --with lxml python scripts/probe_body.py \
  template_unpacked/word/document.xml
```

输出每个顶层元素的 `索引 类型 <样式> 文本预览`。据此回答三个问题：

- 哪些索引要**保留**（封面、声明、目录、末尾 sectPr）；
- 哪些是**示例正文**、需要被替换；
- 模板里章 / 节 / 小节标题用的 `pStyle` 编号分别是什么（填进 `STYLE_MAP`）。

加 `--grep 关键词` 可只看含某文本的行，快速定位。

### 3. 渲染正文 XML

```python
from parse_md import parse_markdown, md_section
from render import render_blocks

blocks = parse_markdown(md_text)
body_xml = render_blocks(blocks, style_map={1: '2', 2: '2', 3: '3', 4: '4'})
```

`md_section(lines, start_pat, end_pats)` 用来按标题切出文档的某一段
（如"正文从第 1 章到参考文献之前"），便于把长文分段注入不同区间。

### 4. 注入

```python
from inject import apply_replacements

apply_replacements('template_unpacked/word/document.xml', [
    # (起, 止, 新XML)  闭区间 [起,止] 整体替换为 新XML
    (43, 47, zh_abstract_xml),   # 替换摘要示例
    (82, 170, body_xml),         # 替换正文示例
    (189, 194, ''),              # 空串 = 纯删除该区间
])
```

区间是**闭区间**、按**原始索引**给定。`inject` 用 rebuild-list 算法
（先收集所有 drop 索引 + inject 点，再一次性重建子元素列表），
多个区间替换互不影响、索引绝不漂移——这是直接边删边改列表时最容易踩的坑。

### 5. 打包并校验

```bash
PYTHONUTF8=1 uv run --with defusedxml --with lxml python \
  pack.py template_unpacked "输出.docx"
PYTHONUTF8=1 uv run --with defusedxml --with lxml python \
  validate.py "输出.docx" --original "模板.docx"
```

看到 `All validations PASSED!` 才算成功。

> **务必传 `--original 模板.docx`**：校验是"差异校验"——以原模板为基线，
> 只报告你新引入的错误。不传它会把模板**自带**的固有问题（很多政府 / 学校
> 模板的 styles.xml 本就不严格合规）也算成新错误，造成误报。

## 关于 unpack / pack / validate 脚本

第 1 步和第 5 步用到的 `unpack.py` / `pack.py` / `validate.py` 是
操作 .docx ZIP 包与做 OOXML 校验的通用工具，**不在本仓库内**。它们来自
Anthropic 官方的 `docx` 技能（随 Claude Code 分发，通常在
`~/.claude/skills/docx/scripts/office/`）。

如果你不用 Claude，也可以用任意等价方式替代：

- **解包 / 打包**：本质就是 unzip / zip。`unpack` = 解压 .docx；`pack` =
  把目录重新压成 .docx（注意 `[Content_Types].xml` 要在包内）。
- **校验**（可选）：用 OOXML 的 XSD schema 校验 `document.xml` 是否合规。
  跳过校验也能出文档，但容易踩元素顺序的坑（见下）。

## 避坑清单（都是真实踩过的坑）

1. **`pBdr` 子元素顺序**：`<w:pBdr>` 里必须严格按
   `top → left → bottom → right`（再 between、bar）排列。顺序错了校验
   直接报 `This element is not expected`。`ooxml_blocks.code_block` 已按
   正确顺序写好，自己手写边框时务必注意。

2. **`md_section` 会跳过起始标题行**：它从匹配行的**下一行**开始取，所以
   被当作 `start_pat` 的那个标题会丢。最典型是第一章标题——切正文时它正好
   是起点，会消失。解决：用 `render.heading()` 手动把它补回 `body_xml`
   开头（见 `convert_example.build_section_xml` 的 `prepend_title` 参数）。

3. **改完 `document.xml` 又重新 unpack**：重新解包会把它还原成模板原样，
   之前的修改全没了。务必按「解包 → 注入 → 打包」一次走完。

4. **中文文件名 / 含空格路径**：命令里用引号包住完整路径；注意 MSYS / Git
   Bash 下含中文的 shell 变量可能展开异常，必要时直接写完整路径。

5. **OOXML 单位备忘**：`sz` 用半磅（24 = 小四 12pt，21 = 10.5pt，
   30 = 15pt，32 = 16pt）；`spacing line="360" lineRule="auto"` ≈ 1.5
   倍行距；`ind firstLine="480" firstLineChars="200"` = 首行缩进 2 个
   中文字符；颜色用 6 位十六进制 RGB（不带 `#`）。

6. **目录域不会自动刷新**：模板的目录（TOC field）注入正文后页码不会自动
   更新，需在 Word 里按 **F9**（或全选后 F9）手动刷新。

7. **不要用 python-docx 重建整个文档**：它会丢失模板的分节、页眉、编号、
   域代码。坚持「解包 + 区间替换」才能 100% 保留模板。

8. **列表不用 Word 自动编号**：`render._render_list` 把序号直接写进文本，
   而非用 `numPr`。因为 `numPr` 要在 numbering.xml 配套定义
   abstractNum / num，套别人的模板时极易和已有编号冲突。

## 作为 Claude Skill 使用

把整个仓库目录放到 `~/.claude/skills/docx-paper-writer/`（或保持
`md-to-template-docx` 目录名亦可），Claude Code 会读取 `SKILL.md` 的
描述，在你说「按学校模板生成论文 Word」「把 md 套进 docx 模板」「保留
页眉目录只换正文」之类需求时自动调用，按五步流程帮你完成。

## 输出后记得做的收尾（脚本无法替代）

- 在 Word 里按 **F9** 更新目录页码；
- 填写封面的姓名 / 学号 / 导师等占位信息；
- 检查图表：Markdown 里的 ```ascii 代码块只是占位框，正式稿应替换为真实
  图片或矢量图。

## 许可

[MIT](./LICENSE)
