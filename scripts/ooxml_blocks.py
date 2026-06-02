#!/usr/bin/env python3
"""OOXML 片段生成函数库（套版式转换的核心可复用资产）。

把 Markdown 元素转成"贴合模板版式"的 WordprocessingML XML 字符串。
设计理念：不自造样式，而是复用模板已有的段落样式（pStyle），
正文段落则用内联 rPr/pPr 显式设定中文论文常见版式（宋体+TNR、小四、
1.5 倍行距、首行缩进 2 字符），这样生成的内容能和模板原有排版无缝衔接。

为什么用字符串拼 XML 而不用 python-docx：
模板里有大量自定义编号样式、页眉分节、域代码（目录），python-docx
往往会丢失或破坏这些；直接在 unpack 出的 document.xml 上做"区间替换"
能 100% 保留模板其余部分。

单位备忘（OOXML）：
- sz/szCs 用半磅：24=12pt(小四)，30=15pt，32=16pt，21=10.5pt
- spacing line=360 + lineRule=auto 约等于 1.5 倍行距
- ind firstLine=480 firstLineChars=200 = 首行缩进 2 个中文字符
- 颜色用 6 位十六进制 RGB（不带 #）

各函数返回 XML 字符串；多个段落直接字符串拼接即可。
"""

FONT_BODY = ('<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
             'w:eastAsia="宋体" w:cs="Times New Roman"/>')
FONT_MONO = ('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" '
             'w:eastAsia="宋体" w:cs="Consolas"/>')


def esc(s):
    """XML 文本转义。只需处理这三个字符；引号在文本节点内无需转义。"""
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def run(text, bold=False, mono=False):
    """生成一个文本 run（w:r）。

    mono=True 用等宽字体（行内代码/代码块）；bold=True 加粗。
    xml:space=preserve 保证首尾空格不被吞掉。
    """
    rpr = []
    rpr.append(FONT_MONO if mono else FONT_BODY)
    if bold:
        rpr.append('<w:b/><w:bCs/>')
    if mono:
        rpr.append('<w:sz w:val="20"/><w:szCs w:val="20"/>')
    else:
        rpr.append('<w:sz w:val="24"/><w:szCs w:val="24"/>')
    rpr_xml = '<w:rPr>%s</w:rPr>' % ''.join(rpr)
    return (f'<w:r>{rpr_xml}'
            f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r>')


def runs_from_inline(text):
    """解析行内 Markdown 标记（**加粗** 与 `行内代码`），生成多个 run。

    用简单的分段扫描而非完整 Markdown 解析：先按 ` 切出代码段，
    再在非代码段里按 ** 切出加粗段。对论文正文足够用，也避免引入依赖。
    """
    out = []
    # 先按反引号切分代码 / 非代码
    segments = text.split('`')
    for i, seg in enumerate(segments):
        if i % 2 == 1:  # 奇数段是行内代码
            if seg:
                out.append(run(seg, mono=True))
            continue
        # 偶数段：再处理 **加粗**
        parts = seg.split('**')
        for j, p in enumerate(parts):
            if not p:
                continue
            out.append(run(p, bold=(j % 2 == 1)))
    return ''.join(out) if out else run('')


def para_body(text, indent=True):
    """正文段落：宋体+TNR、小四、1.5 倍行距、首行缩进 2 字符。"""
    ppr = '<w:spacing w:line="360" w:lineRule="auto"/>'
    if indent:
        ppr += '<w:ind w:firstLine="480" w:firstLineChars="200"/>'
    ppr += (f'<w:rPr>{FONT_BODY}'
            f'<w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr>')
    return f'<w:p><w:pPr>{ppr}</w:pPr>{runs_from_inline(text)}</w:p>'


def heading(text, level, style_map=None):
    """标题段落，套用模板的标题样式 pStyle。

    style_map 把 Markdown 标题级别映射到模板 styleId。务必先用
    probe_body.py / styles.xml 确认模板里章/节/小节对应的 styleId，
    再传进来——不同模板编号不同（本项目模板是 2/3/4）。
    """
    style_map = style_map or {1: '2', 2: '2', 3: '3', 4: '4'}
    style = style_map.get(level, style_map.get(max(style_map), '4'))
    return (f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
            f'<w:r><w:rPr><w:rFonts w:hint="eastAsia"/></w:rPr>'
            f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>')


def code_block(lines):
    """代码块 / ASCII 图：等宽灰底框。

    踩坑点：w:pBdr 的子元素必须按固定顺序 top, left, bottom, right
    (再之后才是 between, bar)。顺序错了 OOXML 校验会直接报
    "This element is not expected"。这是本工作流最容易翻车的地方。

    每行一个段落，共享上下左右边框，看起来像一个连续的框。
    """
    shading = '<w:shd w:val="clear" w:color="auto" w:fill="F5F5F5"/>'
    top = '<w:top w:val="single" w:sz="4" w:space="4" w:color="BBBBBB"/>'
    bot = '<w:bottom w:val="single" w:sz="4" w:space="4" w:color="BBBBBB"/>'
    # 顺序严格：top -> left -> bottom -> right
    pbdr = ('<w:pBdr>' + top +
            '<w:left w:val="single" w:sz="4" w:space="4" w:color="BBBBBB"/>' +
            bot +
            '<w:right w:val="single" w:sz="4" w:space="4" w:color="BBBBBB"/>'
            '</w:pBdr>')
    out = []
    for ln in lines:
        ppr = (f'<w:pPr>{pbdr}{shading}'
               f'<w:spacing w:line="240" w:lineRule="auto"/>'
               f'<w:rPr>{FONT_MONO}<w:sz w:val="20"/>'
               f'<w:szCs w:val="20"/></w:rPr></w:pPr>')
        # 代码原样输出，不解析行内标记
        out.append(f'<w:p>{ppr}{run(ln, mono=True)}</w:p>')
    return ''.join(out)


def three_line_table(rows, header=True, width=9070):
    """三线表（学术规范）：粗顶线、表头下细线、粗底线，无竖线。

    rows: 二维列表，第一行可作表头。width 为表格总宽（dxa，约 1/1440 英寸）。
    通过 tblBorders 只设 top/bottom + insideH，不设竖线与外侧左右线，
    再单独给表头行加底边框，得到经典三线表观感。
    """
    n = len(rows[0]) if rows else 1
    col_w = width // n
    # 三线表边框：粗 top/bottom，细 insideH（用于表头分隔）；无竖线
    borders = (
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '</w:tblBorders>')
    tblpr = (f'<w:tblPr><w:tblW w:w="{width}" w:type="dxa"/>'
             f'<w:jc w:val="center"/>{borders}'
             f'<w:tblLook w:val="0000"/></w:tblPr>')
    grid = '<w:tblGrid>' + ''.join(
        f'<w:gridCol w:w="{col_w}"/>' for _ in range(n)) + '</w:tblGrid>'

    body = []
    for ri, row in enumerate(rows):
        is_head = header and ri == 0
        cells = []
        for c in row:
            # 表头行单独加一条底边框，强化"表头下细线"
            tcpr = f'<w:tcW w:w="{col_w}" w:type="dxa"/>'
            if is_head:
                tcpr += ('<w:tcBorders><w:bottom w:val="single" w:sz="6" '
                         'w:space="0" w:color="000000"/></w:tcBorders>')
            cell_runs = run(str(c), bold=is_head)
            cells.append(
                f'<w:tc><w:tcPr>{tcpr}</w:tcPr>'
                f'<w:p><w:pPr><w:jc w:val="center"/>'
                f'<w:rPr>{FONT_BODY}<w:sz w:val="21"/>'
                f'<w:szCs w:val="21"/></w:rPr></w:pPr>{cell_runs}</w:p></w:tc>')
        body.append('<w:tr>' + ''.join(cells) + '</w:tr>')
    return f'<w:tbl>{tblpr}{grid}' + ''.join(body) + '</w:tbl>'
