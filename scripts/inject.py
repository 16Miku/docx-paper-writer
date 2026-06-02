#!/usr/bin/env python3
"""把生成的 XML 片段注入模板 document.xml 的指定区间。

这是套版式转换的"装配"环节。核心难点是：替换是按 body 顶层元素的
索引区间进行的（哪些保留、哪些替换、哪些删除），但如果边替换边改
children 列表，后面的索引就会漂移、对不上。

解决办法是 rebuild-list（重建列表）模式：先收集所有"要丢弃的索引"
和"要在某索引前注入的 XML"，再一次性扫描原 children，按规则重建
新列表，最后清空 body 重新挂上。这样任何替换都基于原始索引，绝不漂移。

用法（作为库导入）：
    from inject import apply_replacements
    apply_replacements(
        'template_unpacked/word/document.xml',
        [
            # (起, 止, 新XML)  闭区间，[起,止] 全部替换为 新XML
            (43, 47, zh_abstract_xml),
            (82, 170, body_xml),
            (189, 194, ''),        # 新XML 为空串 = 纯删除该区间
        ])

约定：区间是闭区间 [start, end]，会被整体替换为一段 XML（可含多个
段落/表格）。新 XML 放在 start 处，start+1..end 全部丢弃。
"""
import sys
from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NSMAP = {'w': W}


def _w(tag):
    return '{%s}%s' % (W, tag)


def apply_replacements(document_path, replacements):
    """对 document.xml 应用一组区间替换，原地写回。

    replacements: [(start, end, xml_str), ...] 闭区间，按原始索引。
    返回 (旧元素数, 新元素数) 便于核对。
    """
    parser = etree.XMLParser(remove_blank_text=False, huge_tree=True)
    tree = etree.parse(document_path, parser)
    root = tree.getroot()
    body = root.find(_w('body'))
    children = list(body)
    old_count = len(children)

    # 建立：drop 集合（要丢弃的索引）与 inject 字典（在某索引前插入的片段列表）
    drop = set()
    inject = {}  # index -> [Element, ...]
    for start, end, xml in replacements:
        for k in range(start, end + 1):
            drop.add(k)
        frag = _frag_to_elements(xml) if xml else []
        inject.setdefault(start, [])
        inject[start].extend(frag)

    # 重建 children：遇到 inject 点先插入新片段，再决定原元素是否保留
    new_children = []
    for idx, el in enumerate(children):
        if idx in inject:
            new_children.extend(inject[idx])
        if idx not in drop:
            new_children.append(el)
    # 处理 inject 落在末尾（idx == len）的极端情况
    if len(children) in inject:
        new_children.extend(inject[len(children)])

    # 清空 body 再挂上新列表
    for el in list(body):
        body.remove(el)
    for el in new_children:
        body.append(el)

    tree.write(document_path, xml_declaration=True,
               encoding='UTF-8', standalone=True)
    return old_count, len(new_children)


def _frag_to_elements(xml_str):
    """把一段（可能含多个顶层元素的）XML 字符串解析成 Element 列表。

    用一个带 w 命名空间声明的临时根包起来再解析，避免裸片段无前缀。
    """
    wrapped = ('<root xmlns:w="%s">%s</root>') % (W, xml_str)
    frag_root = etree.fromstring(wrapped.encode('utf-8'))
    return list(frag_root)


if __name__ == '__main__':
    print(__doc__)
    sys.exit(0)
