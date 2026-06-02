#!/usr/bin/env python3
"""渲染分派层：把 parse_md 的 block 列表转成贴合模板的 OOXML 字符串。

这是 parse_md（结构化）与 ooxml_blocks（版式生成）之间的胶水。
按 block['type'] 分派到对应生成函数，最后把所有片段拼成一段可注入
document.xml 的 XML。

设计要点：
- heading 的级别→styleId 映射由调用方通过 style_map 传入，因为不同
  模板的 styleId 不同（务必先用 probe_body.py 看清模板）。
- 不在这里做"章标题补回"等业务逻辑——那属于编排脚本（见 SKILL.md
  的 md_section 跳过起始行的坑）。这里只做忠实的 block→XML 转换。

用法（作为库导入）：
    from parse_md import parse_markdown
    from render import render_blocks
    blocks = parse_markdown(md_text)
    body_xml = render_blocks(blocks, style_map={1: '2', 2: '2', 3: '3', 4: '4'})
"""
import sys

from ooxml_blocks import (para_body, heading, code_block,
                          three_line_table, run, runs_from_inline)


def render_blocks(blocks, style_map=None):
    """把 block 列表渲染成拼接好的 OOXML 字符串。

    style_map: {markdown标题级别: 模板styleId}，传给 heading()。
    """
    out = []
    for b in blocks:
        t = b.get('type')
        if t == 'heading':
            out.append(heading(b['text'], b['level'], style_map))
        elif t == 'para':
            out.append(para_body(b['text']))
        elif t == 'code':
            out.append(code_block(b['lines']))
        elif t == 'table':
            out.append(three_line_table(b['rows']))
        elif t == 'list':
            out.append(_render_list(b))
        # 未知类型静默跳过，避免污染正文
    return ''.join(out)


def _render_list(block):
    """列表渲染成普通段落：有序加 "1. " 前缀，无序加 "• "。

    不用 Word 的自动编号（numPr），因为那要在 numbering.xml 里配套定义
    abstractNum/num，套版式时容易和模板已有编号冲突。直接把序号写进
    文本最稳妥，也便于复制粘贴。列表项不缩进首行，但整体左侧留一点。
    """
    out = []
    ordered = block.get('ordered', False)
    items = block.get('items', [])
    for i, item in enumerate(items, 1):
        prefix = f'{i}. ' if ordered else '\u2022 '
        ppr = ('<w:spacing w:line="360" w:lineRule="auto"/>'
               '<w:ind w:left="480" w:leftChars="200" '
               'w:hanging="240" w:hangingChars="100"/>')
        # 前缀用普通 run，内容走行内标记解析
        body = run(prefix) + runs_from_inline(item)
        out.append(f'<w:p><w:pPr>{ppr}</w:pPr>{body}</w:p>')
    return ''.join(out)


if __name__ == '__main__':
    print(__doc__)
    sys.exit(0)
