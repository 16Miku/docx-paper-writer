---
name: md-to-template-docx
description: >-
  把 Markdown 文档套进一份已有的 Word 模板（.docx），保留模板的封面、
  页眉页脚、分节、目录域、自定义编号等全部版式，只替换正文内容。适用于
  毕业论文、技术报告、标书、公文等"必须用指定模板、但内容是 Markdown
  写的"场景。当用户提到"按学校/公司模板生成 Word""把 md 套进 docx
  模板""论文排版""模板里填正文""保留页眉目录只换内容"时，即使没有明确
  说"套版式"，也应使用本 skill。注意：这不是 md→docx 的普通转换
  （那种用 pandoc 即可），本 skill 专解决"必须严格贴合既有模板版式"
  这一难题。
---

# md-to-template-docx：把 Markdown 套进 Word 模板

## 这个 skill 解决什么问题

普通 md→docx 工具（pandoc、python-docx 从零建文档）会**丢掉模板**：
封面、页眉页脚、分节符、目录域代码（TOC field）、自定义多级编号样式
往往无法保留或会被破坏。但论文/标书/公文场景里，模板版式是硬性要求，
内容反而是次要的。

核心思路是**外科手术式区间替换**：把模板 .docx 解包成 XML，看清正文
`<w:body>` 里每个顶层元素的索引，只把"示例正文"那几段替换成由
Markdown 生成的、贴合模板样式的新段落，模板其余部分一个字节都不动。
这样 100% 保留版式。

## 依赖与环境

- Python，用 `uv run --with <pkg>` 拉临时依赖，不污染环境
- `lxml`：生成/注入阶段解析 XML（`uv run --with lxml`）
- `defusedxml`：docx skill 的 unpack/pack 需要（`uv run --with defusedxml`）
- **docx skill**：复用它的 `unpack.py` / `pack.py` / `validate.py`
  （通常在 `<skills>/docx/scripts/office/`，先用 Glob 确认路径）
- Windows + 中文内容：命令前加 `PYTHONUTF8=1`，否则中文易乱码
- 文件名含中文/空格：用变量存路径并加引号，别直接拼进命令行

## 本 skill 自带的脚本（scripts/）

| 脚本 | 作用 |
|------|------|
| `probe_body.py` | 探查 document.xml 的 body 顶层元素：索引/类型/样式/文本预览，用来定位替换区间 |
| `parse_md.py` | 轻量 Markdown 解析：切成 heading/para/list/code/table 的 block 列表 |
| `ooxml_blocks.py` | OOXML 片段生成函数库（正文段落/标题/代码框/三线表），贴合中文论文版式 |
| `render.py` | 把 block 列表分派到 ooxml_blocks 生成函数，拼成可注入的 XML |
| `inject.py` | 按 body 原始索引做区间替换（rebuild-list 防漂移），原地写回 |
| `convert_example.py` | 端到端编排示例，**按你的模板改区间后即可用** |

## 五步工作流

把下面五步当成固定流程。每一步都有对应脚本，照着做即可。

### 1. 解包模板（unpack）

先用 Glob 找到 docx skill 的 office 脚本，再解包：

```bash
PYTHONUTF8=1 uv run --with defusedxml python \
  <skills>/docx/scripts/office/unpack.py "模板.docx" template_unpacked
```

解出来后正文在 `template_unpacked/word/document.xml`，页眉在
`word/headerN.xml`，样式在 `word/styles.xml`。

### 2. 探查结构（probe）

这是**最关键**的一步——不看清结构就改，必翻车：

```bash
PYTHONUTF8=1 uv run --with lxml python scripts/probe_body.py \
  template_unpacked/word/document.xml
```

输出每个顶层元素的 `索引 类型 <样式> 文本预览`。据此回答三个问题：
- 哪些索引是要**保留**的（封面、声明、目录、末尾 sectPr）
- 哪些索引是**示例正文**、需要被替换
- 模板里章/节/小节标题用的 `pStyle` styleId 分别是什么（填进 STYLE_MAP）

用 `--grep 关键词` 可只看含某文本的行，快速定位。

### 3. 渲染正文 XML（parse + render）

把 Markdown 切成 block，再渲染成贴合模板样式的 XML：

```python
from parse_md import parse_markdown, md_section
from render import render_blocks
blocks = parse_markdown(md_text)
body_xml = render_blocks(blocks, style_map={1:'2', 2:'2', 3:'3', 4:'4'})
```

`md_section(lines, start_pat, end_pats)` 用来按标题切出文档某一段
（如"正文从第1章到参考文献之前"），便于把长文分段注入不同区间。

### 4. 注入（inject）

按第 2 步看到的索引，配置区间替换并注入：

```python
from inject import apply_replacements
apply_replacements('template_unpacked/word/document.xml', [
    # (起, 止, 新XML)  闭区间 [起,止] 整体替换为 新XML
    (43, 47, zh_abstract_xml),   # 替换摘要示例
    (82, 170, body_xml),         # 替换正文示例
    (189, 194, ''),              # 空串 = 纯删除该区间
])
```

区间是**闭区间**，按**原始索引**给定。inject 用 rebuild-list 算法
（先收集所有 drop 索引 + inject 点，再一次性重建 children 列表），
所以多个区间替换互不影响、索引绝不漂移——这是直接边删边改列表时
最容易出的 bug。

### 5. 打包并校验（pack + validate）

```bash
PYTHONUTF8=1 uv run --with defusedxml python \
  <skills>/docx/scripts/office/pack.py template_unpacked "输出.docx"
PYTHONUTF8=1 uv run --with defusedxml --with lxml python \
  <skills>/docx/scripts/office/validate.py "输出.docx" --original "模板.docx"
```

validate 报 "All validations PASSED!" 才算成功。报错最常见的是
OOXML 元素顺序问题（见下方避坑清单）。

**务必传 `--original 模板.docx`**：validate 是"差异校验"——以原模板
为基线，只报告你新引入的错误。不传 `--original` 会把模板**自带**的
固有问题（很多政府/学校模板的 styles.xml 本就不严格合规，如
uiPriority 元素顺序）也算成新错误，造成误报。pack/validate 都要
`--with defusedxml --with lxml` 两个依赖。

## 避坑清单（都是真实踩过的坑）

1. **pBdr 子元素顺序**：`<w:pBdr>` 里必须严格按 `top → left →
   bottom → right`（再 between、bar）排列。顺序错了 validate 直接
   报 "This element is not expected"。`ooxml_blocks.code_block` 已按
   正确顺序写好，自己手写边框时务必注意。

2. **md_section 跳过起始标题行**：`md_section` 从匹配行的**下一行**
   开始取，所以被当作 `start_pat` 的那个标题会丢。最典型是第一章
   标题（第1章 绪论）——切正文时它正好是起点，会消失。解决：用
   `render.heading()` 手动把它补回 `body_xml` 开头（见
   `convert_example.build_section_xml` 的 `prepend_title` 参数）。
   章 2~N 的标题在区间内部，不受影响。

3. **改 document.xml 后又重新 unpack**：重新解包会把 document.xml
   还原成模板原样，之前的修改全没了。务必按"解包→注入→打包"的顺序
   一次走完；若中途要重来，记得重新执行注入。改 headerN.xml 同理。

4. **中文文件名 / 路径含空格**：Glob 找文件，命令里用变量+双引号，
   别把中文路径裸拼进 bash 命令（会报 unexpected EOF）。

5. **OOXML 单位备忘**：sz 用半磅（24=小四12pt，21=10.5pt，
   30=15pt，32=16pt）；`spacing line="360" lineRule="auto"` ≈ 1.5
   倍行距；`ind firstLine="480" firstLineChars="200"` = 首行缩进
   2 个中文字符；颜色用 6 位十六进制 RGB（不带 #）。

6. **目录域不会自动刷新**：模板的目录（TOC field）注入正文后页码
   不会自动更新。这是 Word 的域机制，需用户在 Word 里按 F9（或全选
   后 F9）手动更新。生成后提醒用户这一步。

7. **不要用 python-docx 重建整个文档**：它会丢失模板的分节、页眉、
   编号、域代码。坚持"解包 + 区间替换"，才能 100% 保留模板。

8. **列表不用 Word 自动编号**：`render._render_list` 把序号直接写进
   文本，而非用 numPr。因为 numPr 要在 numbering.xml 配套定义
   abstractNum/num，套别人的模板时极易和已有编号冲突。

## 输出后给用户的提醒

生成成功后，主动提醒用户在 Word 里做这几件收尾（脚本无法替代）：
- 按 F9 更新目录页码
- 填写封面的姓名/学号/导师等占位信息
- 检查图表：Markdown 里的 ```ascii 代码块只是占位框，正式稿应替换为
  真实图片或矢量图

## scripts 之间的关系

```
parse_md.py  ──→  render.py  ──→  inject.py
(MD→blocks)      (blocks→XML)    (XML→document.xml)
                     │
              ooxml_blocks.py
              (版式生成函数库)

probe_body.py 独立使用，用来在动手前看清结构。
convert_example.py 把上面全部串起来，是改写起点。
```
