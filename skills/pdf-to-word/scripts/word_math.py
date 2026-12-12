"""轻量 OOXML 数学公式构造辅助函数，用于经人工对照原图确认的公式。"""
from docx.oxml import OxmlElement

def text(value):
    run=OxmlElement('m:r');node=OxmlElement('m:t')
    node.text=str(value);run.append(node)
    return run

def _container(tag, values):
    node=OxmlElement(tag)
    if isinstance(values,str):values=[values]
    for value in values:node.append(text(value) if isinstance(value,str) else value)
    return node

def subscript(base,index):
    node=OxmlElement('m:sSub')
    node.extend([_container('m:e',base),_container('m:sub',index)])
    return node

def superscript(base,index):
    node=OxmlElement('m:sSup')
    node.extend([_container('m:e',base),_container('m:sup',index)])
    return node

def fraction(numerator,denominator):
    node=OxmlElement('m:f')
    node.extend([_container('m:num',numerator),_container('m:den',denominator)])
    return node

def append_equation(paragraph,parts):
    """传入字符串或新创建的元素；OOXML 节点不可重复插入。"""
    node=_container('m:oMath',parts)
    paragraph._p.append(node)
    # 避免固定段落行距截断分式高度。
    paragraph.paragraph_format.line_spacing=1.25
    return node
