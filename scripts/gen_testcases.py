"""
测试用例 Excel 生成器 (v2 新版 8列格式)
==========================================
从 v2 规范 XMind 文件生成测试用例 Excel。

8列格式: 用例编号|功能模块|子模块|测试方向|用例标题|预置条件|操作步骤|预期结果

用法:
    from scripts.gen_testcases import parse_xmind, generate_excel
    cases = parse_xmind("output/需求名/xminds/需求名.xmind")
    generate_excel(cases, "output/需求名/testcases/需求名.xlsx")

    # 或直接运行
    python scripts/gen_testcases.py <xmind_path> [output_path]
"""

import zipfile
import json
import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from collections import OrderedDict

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter

# ── 项目根目录推导 ──────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ── 反向关键词 ──────────────────────────────────────────────
REVERSE_KEYWORDS = [
    '失败', '异常', '超时', '边界', '不可', '未', '无效',
    '错误', '空', '不存在', '已过期', '无法', '不允许', '拒绝'
]


def detect_direction(case_name: str) -> str:
    for kw in REVERSE_KEYWORDS:
        if kw in case_name:
            return '反向'
    return '正向'


def parse_xmind(xmind_path: str) -> list[dict]:
    """
    解析 XMind 文件（支持 XML 和 JSON 两种格式），
    返回统一结构的用例列表。
    """
    xmind_path = Path(xmind_path)

    with zipfile.ZipFile(xmind_path, 'r') as zf:
        file_list = zf.namelist()

        if 'content.json' in file_list:
            return _parse_json(zf)
        elif 'content.xml' in file_list:
            return _parse_xml(zf)
        else:
            raise ValueError(f'无法识别的 XMind 格式: {xmind_path}')


def _parse_json(zf: zipfile.ZipFile) -> list[dict]:
    """解析 XMind 2020+ JSON 格式"""
    with zf.open('content.json') as f:
        content = json.load(f)

    sheet = content[0]
    root = sheet['rootTopic']

    cases = []

    def walk(node, current_module=None, current_submodule=None, current_precondition=None):
        title = node.get('title', '')

        if '📦 [模块]' in title:
            current_module = _extract_marker_text(title, '📦 [模块]')
        if '📦 [子模块]' in title:
            current_submodule = _extract_marker_text(title, '📦 [子模块]')
        if '🔧 [前置条件]' in title:
            pre = _extract_marker_text(title, '🔧 [前置条件]')
            current_precondition = pre if pre and pre != '无' else '无'

        if '📝 [用例名称]' in title:
            case_name = _extract_marker_text(title, '📝 [用例名称]')
            direction = detect_direction(case_name)
            steps, expected = _extract_steps_json(node)

            cases.append({
                'module': current_module or '未知模块',
                'submodule': current_submodule or '未知子模块',
                'direction': direction,
                'title': case_name,
                'precondition': current_precondition or '无',
                'steps': '\n'.join(f'{i+1}. {s}' for i, s in enumerate(steps)),
                'expected': '\n'.join(f'{i+1}. {e}' for i, e in enumerate(expected)),
                'step_count': len(steps),
            })

        for child in node.get('children', {}).get('attached', []):
            walk(child, current_module, current_submodule, current_precondition)

    walk(root)
    return cases


def _parse_xml(zf: zipfile.ZipFile) -> list[dict]:
    """解析 XMind XML 格式"""
    NS = 'urn:xmind:xmap:xmlns:content:2.0'

    with zf.open('content.xml') as f:
        tree = ET.parse(f)

    root = tree.getroot()
    sheet = root.find(f'{{{NS}}}sheet')
    root_topic = sheet.find(f'{{{NS}}}topic')

    def get_title(topic):
        el = topic.find(f'{{{NS}}}title')
        return el.text if el is not None and el.text else ''

    def get_children(topic):
        children_el = topic.find(f'{{{NS}}}children')
        if children_el is None:
            return []
        topics_el = children_el.find(f'{{{NS}}}topics')
        if topics_el is None:
            return []
        return topics_el.findall(f'{{{NS}}}topic')

    cases = []

    def walk(topic, current_module=None, current_submodule=None, current_precondition=None):
        title = get_title(topic)

        if '📦 [模块]' in title:
            current_module = _extract_marker_text(title, '📦 [模块]')
        if '📦 [子模块]' in title:
            current_submodule = _extract_marker_text(title, '📦 [子模块]')
        if '🔧 [前置条件]' in title:
            pre = _extract_marker_text(title, '🔧 [前置条件]')
            current_precondition = pre if pre and pre != '无' else '无'

        if '📝 [用例名称]' in title:
            case_name = _extract_marker_text(title, '📝 [用例名称]')
            direction = detect_direction(case_name)
            steps, expected = _extract_steps_xml(topic, get_title, get_children)

            cases.append({
                'module': current_module or '未知模块',
                'submodule': current_submodule or '未知子模块',
                'direction': direction,
                'title': case_name,
                'precondition': current_precondition or '无',
                'steps': '\n'.join(f'{i+1}. {s}' for i, s in enumerate(steps)),
                'expected': '\n'.join(f'{i+1}. {e}' for i, e in enumerate(expected)),
                'step_count': len(steps),
            })

        for child in get_children(topic):
            walk(child, current_module, current_submodule, current_precondition)

    walk(root_topic)
    return cases


def _extract_marker_text(title: str, marker: str) -> str:
    """从标题中提取标记后的文本"""
    idx = title.find(marker)
    if idx >= 0:
        return title[idx + len(marker):].strip()
    return title


def _extract_steps_json(node) -> tuple[list[str], list[str]]:
    """从 JSON 节点中提取步骤和预期"""
    steps = []
    expected = []
    for child in node.get('children', {}).get('attached', []):
        child_title = child.get('title', '')
        # 尝试匹配编号格式 "N. 步骤文本"
        step_match = re.match(r'^\d+\.\s+(.+)', child_title)
        if step_match:
            steps.append(step_match.group(1))
            # 预期是步骤的子节点
            for sub in child.get('children', {}).get('attached', []):
                sub_title = sub.get('title', '')
                exp_match = re.match(r'^\d+\.\s+(.+)', sub_title)
                if exp_match:
                    expected.append(exp_match.group(1))
    return steps, expected


def _extract_steps_xml(topic, get_title, get_children) -> tuple[list[str], list[str]]:
    """从 XML 节点中提取步骤和预期"""
    steps = []
    expected = []
    for child in get_children(topic):
        child_title = get_title(child)
        step_match = re.match(r'^\d+\.\s+(.+)', child_title)
        if step_match:
            steps.append(step_match.group(1))
            for sub in get_children(child):
                sub_title = get_title(sub)
                exp_match = re.match(r'^\d+\.\s+(.+)', sub_title)
                if exp_match:
                    expected.append(exp_match.group(1))
    return steps, expected


def generate_excel(cases: list[dict], output_path: str = None,
                   requirement_name: str = None) -> str:
    """
    生成 8列测试用例 Excel:
    用例编号|功能模块|子模块|测试方向|用例标题|预置条件|操作步骤|预期结果
    """
    if output_path is None:
        output_path = PROJECT_ROOT / 'output' / 'testcases.xlsx'
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()

    # ── Sheet 1: 测试用例 ──
    ws1 = wb.active
    ws1.title = '测试用例'

    # 样式
    header_font = Font(name='微软雅黑', bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell_align = Alignment(vertical='top', wrap_text=True)
    cell_align_center = Alignment(horizontal='center', vertical='top', wrap_text=True)
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    reverse_fill = PatternFill(start_color='FFF2CC', end_color='FFF2CC', fill_type='solid')

    headers = ['用例编号', '功能模块', '子模块', '测试方向', '用例标题', '预置条件', '操作步骤', '预期结果']
    for col, header in enumerate(headers, 1):
        cell = ws1.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    col_widths = [8, 18, 24, 8, 45, 40, 55, 55]
    for i, w in enumerate(col_widths, 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    # 写入数据
    for idx, case in enumerate(cases):
        row = idx + 2
        ws1.cell(row=row, column=1, value=idx + 1)
        ws1.cell(row=row, column=2, value=case['module'])
        ws1.cell(row=row, column=3, value=case['submodule'])
        ws1.cell(row=row, column=4, value=case['direction'])
        ws1.cell(row=row, column=5, value=case['title'])
        ws1.cell(row=row, column=6, value=case['precondition'])
        ws1.cell(row=row, column=7, value=case['steps'])
        ws1.cell(row=row, column=8, value=case['expected'])

        row_fill = reverse_fill if case['direction'] == '反向' else None
        for col in range(1, 9):
            cell = ws1.cell(row=row, column=col)
            cell.alignment = cell_align_center if col <= 4 else cell_align
            cell.border = thin_border
            if row_fill:
                cell.fill = row_fill

        ws1.row_dimensions[row].height = max(30, case.get('step_count', 1) * 22)

    # 合并单元格：功能模块列
    last_module = None
    module_start = 2
    for idx, case in enumerate(cases):
        row = idx + 2
        if case['module'] != last_module:
            if last_module is not None and module_start < row - 1:
                ws1.merge_cells(start_row=module_start, start_column=2,
                                end_row=row - 1, end_column=2)
            last_module = case['module']
            module_start = row
    if module_start < len(cases) + 1:
        ws1.merge_cells(start_row=module_start, start_column=2,
                        end_row=len(cases) + 1, end_column=2)

    # 合并单元格：子模块列
    last_submodule = None
    sub_start = 2
    for idx, case in enumerate(cases):
        row = idx + 2
        if case['submodule'] != last_submodule:
            if last_submodule is not None and sub_start < row - 1:
                ws1.merge_cells(start_row=sub_start, start_column=3,
                                end_row=row - 1, end_column=3)
            last_submodule = case['submodule']
            sub_start = row
    if sub_start < len(cases) + 1:
        ws1.merge_cells(start_row=sub_start, start_column=3,
                        end_row=len(cases) + 1, end_column=3)

    ws1.freeze_panes = 'A2'
    ws1.auto_filter.ref = f'A1:H{len(cases) + 1}'
    ws1.row_dimensions[1].height = 30

    # ── Sheet 2: 需求信息 ──
    ws2 = wb.create_sheet('需求信息')
    forward_count = sum(1 for c in cases if c['direction'] == '正向')
    reverse_count = sum(1 for c in cases if c['direction'] == '反向')

    name = requirement_name or output_path.stem
    info = [
        ('需求名称', name),
        ('生成日期', ''),
        ('', ''),
        ('用例统计', ''),
        ('正向场景', f'{forward_count} 条'),
        ('反向场景', f'{reverse_count} 条'),
        ('总计', f'{len(cases)} 条'),
        ('', ''),
        ('覆盖子模块', ''),
    ]

    sub_counts = OrderedDict()
    for c in cases:
        key = f'{c["module"]} → {c["submodule"]}'
        sub_counts[key] = sub_counts.get(key, 0) + 1
    for k, v in sub_counts.items():
        info.append((f'  {k}', f'{v} 条'))

    for row_idx, (label, value) in enumerate(info, 1):
        cell_a = ws2.cell(row=row_idx, column=1, value=label)
        cell_b = ws2.cell(row=row_idx, column=2, value=value)
        if label in ('需求名称', '用例统计', '覆盖子模块'):
            cell_a.font = Font(name='微软雅黑', bold=True, size=11)
        cell_a.alignment = Alignment(vertical='top')
        cell_b.alignment = Alignment(vertical='top', wrap_text=True)

    ws2.column_dimensions['A'].width = 25
    ws2.column_dimensions['B'].width = 70

    # ── Sheet 3: 前置条件映射明细 ──
    ws3 = wb.create_sheet('前置条件映射明细')
    map_headers = ['用例编号', '用例标题', '子模块', '前置条件', '备注']
    for col, h in enumerate(map_headers, 1):
        cell = ws3.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    map_widths = [8, 45, 24, 40, 15]
    for i, w in enumerate(map_widths, 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    for idx, case in enumerate(cases):
        row = idx + 2
        row_data = [idx + 1, case['title'], case['submodule'], case['precondition'], '']
        for col, val in enumerate(row_data, 1):
            cell = ws3.cell(row=row, column=col, value=val)
            cell.alignment = cell_align
            cell.border = thin_border

    ws3.freeze_panes = 'A2'

    # ── 保存 ──
    # 尝试覆盖，如果文件被占用则加时间戳
    try:
        wb.save(output_path)
    except PermissionError:
        import datetime
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        output_path = output_path.parent / f'{output_path.stem}_{ts}{output_path.suffix}'
        wb.save(output_path)

    return str(output_path)


# ── CLI ──────────────────────────────────────────────────────
if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print('用法: python gen_testcases.py <xmind_path> [output_path]')
        print('示例: python gen_testcases.py output/配网/xminds/配网.xmind')
        sys.exit(1)

    xmind_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else None
    requirement_name = Path(xmind_path).parent.parent.name

    cases = parse_xmind(xmind_path)
    path = generate_excel(cases, output_path, requirement_name)

    forward = sum(1 for c in cases if c['direction'] == '正向')
    reverse = sum(1 for c in cases if c['direction'] == '反向')
    print(f'Excel saved to: {path}')
    print(f'Total: {len(cases)} cases (正向 {forward} / 反向 {reverse})')
