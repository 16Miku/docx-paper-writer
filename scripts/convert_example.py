#!/usr/bin/env python3
"""编排示例：把一篇 Markdown 套进模板 document.xml 的端到端骨架。

这是一个"起点模板"，不是即插即用的通用 CLI——因为每个模板的封面、
声明、目录、章节示例的索引区间都不同，必须先用 probe_body.py 看清
结构，再把下面 REPLACEMENTS 里的 (起, 止) 索引改成你模板的真实区间。

完整套版式流程（详见 SKILL.md）：
  1. 解包模板：docx skill 的 unpack.py 把 .docx 解成目录
  2. 探查结构：probe_body.py document.xml 看每个顶层元素的索引/样式
  3. 在本文件里：按章节切 Markdown、渲染、配置 REPLACEMENTS 区间
  4. 注入：apply_replacements 一次性区间替换
  5. 打包校验：docx skill 的 pack.py + validate.py

运行：
    PYTHONUTF8=1 uv run --with lxml python convert_example.py \\
        path/to/input.md path/to/template_unpacked/word/document.xml
"""
import sys

from parse_md import parse_markdown, md_section
from render import render_blocks
from ooxml_blocks import para_body, heading
from inject import apply_replacements


# 模板标题级别 → styleId。务必先用 probe_body.py 确认！这里是
# "计算机学院模板"的取值：章=2、节=3、小节=4。
STYLE_MAP = {1: '2', 2: '2', 3: '3', 4: '4'}


def build_section_xml(md_lines, start_pat, end_pats, prepend_title=None,
                      title_level=2):
    """切出某一章节的 Markdown、渲染成 XML。

    prepend_title: md_section 会跳过起始标题行本身，如果这一段需要保留
    它的标题（最常见于第一章），把标题文本传进来手动补回。这是本工作流
    最容易踩的坑——章 2~N 的标题在 body 区间内部不受影响，唯独被
    md_section 当作 start_pat 的那个标题会丢。
    """
    section_md = md_section(md_lines, start_pat, end_pats)
    blocks = parse_markdown(section_md)
    xml = render_blocks(blocks, STYLE_MAP)
    if prepend_title:
        xml = heading(prepend_title, title_level, STYLE_MAP) + xml
    return xml


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    md_path, doc_path = sys.argv[1], sys.argv[2]

    with open(md_path, encoding='utf-8') as f:
        md_text = f.read()
    md_lines = md_text.splitlines()

    # ---- 下面是需要按你的模板/文档定制的部分 ----
    # 示例：切出"正文"（第1章到参考文献之前），并手动补回第1章标题。
    body_xml = build_section_xml(
        md_lines,
        start_pat=r'^##\s+第\s*1\s*章',
        end_pats=[r'^##\s+参考文献', r'^#\s+参考文献'],
        prepend_title='第 1 章 绪论',
    )

    # REPLACEMENTS：闭区间 [start, end] 整体替换为 xml。索引来自
    # probe_body.py 的输出。这里仅为占位示例，请改成你的真实区间。
    replacements = [
        # (82, 170, body_xml),   # 把模板正文示例区间替换为生成的正文
    ]
    if not replacements:
        print('请先用 probe_body.py 查看结构，再填写 replacements 区间。',
              file=sys.stderr)
        print('已渲染正文 XML（前 200 字预览）：', file=sys.stderr)
        print(body_xml[:200], file=sys.stderr)
        sys.exit(0)

    old_n, new_n = apply_replacements(doc_path, replacements)
    print(f'注入完成：body 元素 {old_n} -> {new_n}', file=sys.stderr)


if __name__ == '__main__':
    main()
