#!/usr/bin/env python3
"""轻量 Markdown 解析器：把 Markdown 文本切成结构化的 block 列表。

只覆盖论文/报告常见元素，不追求完整 CommonMark——因为输出目标是
OOXML 段落，过度解析反而增加复杂度。每个 block 是一个 dict：

    {'type': 'heading', 'level': 2, 'text': '第 1 章 绪论'}
    {'type': 'para',    'text': '正文文字，可含 **加粗** 和 `代码`'}
    {'type': 'list',    'ordered': True, 'items': ['第一项', '第二项']}
    {'type': 'code',    'lines': ['line1', 'line2']}
    {'type': 'table',   'rows': [['表头1','表头2'], ['a','b']]}

配合 ooxml_blocks.py 的生成函数，render 时按 type 分派即可。

辅助函数 md_section() 用于按标题正则切出文档的某一段（如"摘要到
Abstract 之间"），便于把长文按章节拆开、分别注入模板的不同区间。
注意：md_section 会跳过起始标题行本身——如果你需要保留章标题，
要在 render 时手动补回（这是个常见的坑）。
"""
import re


def parse_markdown(text):
    """把 Markdown 文本解析成 block 列表。"""
    lines = text.split('\n')
    blocks = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 空行：跳过
        if not stripped:
            i += 1
            continue

        # 代码块 ```lang ... ```
        if stripped.startswith('```'):
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith('```'):
                code_lines.append(lines[i])
                i += 1
            i += 1  # 跳过结尾 ```
            blocks.append({'type': 'code', 'lines': code_lines})
            continue

        # 标题 #..######
        m = re.match(r'^(#{1,6})\s+(.*)$', stripped)
        if m:
            blocks.append({'type': 'heading',
                           'level': len(m.group(1)),
                           'text': m.group(2).strip()})
            i += 1
            continue

        # 表格：当前行是 | a | b | 且下一行是分隔行 |---|---|
        if stripped.startswith('|') and i + 1 < n and \
                re.match(r'^\s*\|?[\s:|-]+\|?\s*$', lines[i + 1]):
            rows = []
            # 表头
            rows.append(_split_table_row(stripped))
            i += 2  # 跳过表头与分隔行
            while i < n and lines[i].strip().startswith('|'):
                rows.append(_split_table_row(lines[i].strip()))
                i += 1
            blocks.append({'type': 'table', 'rows': rows})
            continue

        # 有序列表 1. 2. ...
        if re.match(r'^\d+[.、)]\s+', stripped):
            items = []
            while i < n and re.match(r'^\d+[.、)]\s+', lines[i].strip()):
                items.append(re.sub(r'^\d+[.、)]\s+', '',
                                    lines[i].strip()))
                i += 1
            blocks.append({'type': 'list', 'ordered': True,
                           'items': items})
            continue

        # 无序列表 - / * / +
        if re.match(r'^[-*+]\s+', stripped):
            items = []
            while i < n and re.match(r'^[-*+]\s+', lines[i].strip()):
                items.append(re.sub(r'^[-*+]\s+', '', lines[i].strip()))
                i += 1
            blocks.append({'type': 'list', 'ordered': False,
                           'items': items})
            continue

        # 引用块 >：当作普通段落处理（去掉前导 >）
        if stripped.startswith('>'):
            blocks.append({'type': 'para',
                           'text': re.sub(r'^>\s?', '', stripped)})
            i += 1
            continue

        # 默认：普通段落
        blocks.append({'type': 'para', 'text': stripped})
        i += 1

    return blocks


def _split_table_row(row):
    """把 | a | b | c | 切成 ['a','b','c']，去掉首尾空单元。"""
    parts = row.strip().strip('|').split('|')
    return [p.strip() for p in parts]


def md_section(lines, start_pat, end_pats):
    """从 lines 中切出 start_pat 之后、任一 end_pat 之前的文本。

    返回字符串（不含起始标题行本身）。lines 应是 splitlines 后的列表。
    end_pats 是正则列表，遇到第一个匹配就停止。
    """
    start = None
    for idx, ln in enumerate(lines):
        if re.match(start_pat, ln.strip()):
            start = idx + 1
            break
    if start is None:
        return ''
    out = []
    for ln in lines[start:]:
        if any(re.match(p, ln.strip()) for p in end_pats):
            break
        out.append(ln)
    return '\n'.join(out)
