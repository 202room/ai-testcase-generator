"""
测试框架脚本包
==============
包含 XMind 生成器和测试用例 Excel 生成器。

用法:
    from scripts import XMindBuilder, parse_xmind, generate_excel
"""
from .gen_xmind import XMindBuilder, detect_direction
from .gen_testcases import parse_xmind, generate_excel
from .validate_xmind import XMindValidator
