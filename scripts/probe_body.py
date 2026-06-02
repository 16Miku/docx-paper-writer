#!/usr/bin/env python3
"""探查 Word 文档 body 的顶层元素结构。

用途：把模板（已 unpack 的 document.xml）的正文逐元素列出，
显示 [索引] [类型] [pStyle] [是否含 sectPr] [文本预览]，
帮助你定位"哪些元素保留、哪些替换、哪些删除"的精确区间。

这是套版式转换的关键一步：模板里封面/声明/目录/章节示例内容是混在
同一个 body 里的，必须先看清每个顶层段落/表格的索引，才能精准注入。

用法：
    PYTHONUTF8=1 uv run --with lxml python probe_body.py <path/to/document.xml>
    # 可选：--limit N 只看前 N 个；--grep 关键词 只看文本含关键词的行

输出每行形如：
     82 P <2>    第 1 章 绪论
    169 TBL  ::: 角色主要需求管理员管理用户账号...
     20 P        [SECTPR]
"""
import sys
import argparse
from lxml import etree

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def w(tag):
    return W + tag


def text_of(el):
    """收集一个元素下所有 w:t 文本，拼成预览字符串。"""
    parts = [t.text or '' for t in el.iter(w('t'))]
    return ''.join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('document', help='已 unpack 的 word/document.xml 路径')
    ap.add_argument('--limit', type=int, default=0, help='只显示前 N 个元素')
    ap.add_argument('--grep', default='', help='只显示文本含该关键词的行')
    ap.add_argument('--preview', type=int, default=40, help='文本预览截断长度')
    args = ap.parse_args()

    tree = etree.parse(args.document)
    body = tree.getroot().find(w('body'))
    children = list(body)

    for i, el in enumerate(children):
        if args.limit and i >= args.limit:
            break
        tag = etree.QName(el).localname
        if tag == 'p':
            kind = 'P'
        elif tag == 'tbl':
            kind = 'TBL '
        elif tag == 'sectPr':
            kind = 'SECT'
        else:
            kind = tag

        # pStyle
        style = ''
        ppr = el.find(w('pPr'))
        if ppr is not None:
            ps = ppr.find(w('pStyle'))
            if ps is not None:
                style = '<%s>' % ps.get(w('val'))
            # body 末尾的段落级 sectPr 标记
            if ppr.find(w('sectPr')) is not None:
                style = (style + ' [SECTPR]').strip()

        txt = text_of(el).replace('\n', ' ')
        if args.grep and args.grep not in txt:
            continue
        preview = txt[:args.preview]
        if tag == 'tbl':
            preview = '::: ' + preview
        print(f'{i:4d} {kind:5s}{style:7s} {preview}')

    print(f'--- body 顶层元素总数: {len(children)} ---', file=sys.stderr)


if __name__ == '__main__':
    main()
