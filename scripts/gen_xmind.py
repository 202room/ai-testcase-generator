"""
XMind 生成器 (v2 新版 6层结构)
=================================
生成符合 v2 规范的 XMind 文件。

6层结构: 📦[模块] → 📦[子模块] → 🔧[前置条件] → 📝[用例名称] → 📋操作步骤 → ✅预期结果
测试方向从 📝[用例名称] 关键词自动判断。

用法:
    from scripts.gen_xmind import XMindBuilder
    builder = XMindBuilder("需求名称")
    builder.add_case(module, submodule, precondition, case_name, steps, expected)
    builder.save()

    # 或直接运行输出示例
    python scripts/gen_xmind.py
"""

import xml.etree.ElementTree as ET
import uuid
import zipfile
import os
import re
import json
from pathlib import Path

# ── 项目根目录推导 ──────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ── 反向关键词（用于自动判断测试方向） ──────────────────────
REVERSE_KEYWORDS = [
    '失败', '异常', '超时', '边界', '不可', '未', '无效',
    '错误', '空', '不存在', '已过期', '无法', '不允许', '拒绝'
]


def detect_direction(case_name: str) -> str:
    """从用例名称关键词自动判断测试方向：正向/反向"""
    for kw in REVERSE_KEYWORDS:
        if kw in case_name:
            return '反向'
    return '正向'


def _make_topic_xml(title: str, children_topics=None):
    """创建 XML topic 元素（用于旧版 XMind 格式）"""
    topic = ET.Element('topic', {'id': uuid.uuid4().hex[:28]})
    title_el = ET.SubElement(topic, 'title')
    title_el.text = title
    if children_topics:
        children = ET.SubElement(topic, 'children')
        topics_el = ET.SubElement(children, 'topics', {'type': 'attached'})
        for child in children_topics:
            child_title = child[0]
            child_grandkids = child[1] if len(child) > 1 else None
            child_topic = _make_topic_xml(child_title, child_grandkids)
            topics_el.append(child_topic)
    return topic


class XMindBuilder:
    """构建 v2 规范 XMind 文件"""

    def __init__(self, requirement_name: str):
        self.requirement_name = requirement_name
        self._modules: dict[str, dict[str, dict[str, list[dict]]]] = {}
        # structure: module_name → submodule_name → precondition_text → [case_dict, ...]

    @staticmethod
    def _strip_number(text: str) -> str:
        """去除步骤/预期文本中已有的序号前缀（如 '1.xxx' → 'xxx'）"""
        import re
        return re.sub(r'^\d+\.\s*', '', text)

    def add_case(self, module: str, submodule: str, precondition: str,
                 case_name: str, steps: list[str], expected: list[str]):
        """添加一条测试用例（自动去除步骤/预期中的序号前缀）"""
        if module not in self._modules:
            self._modules[module] = {}
        if submodule not in self._modules[module]:
            self._modules[module][submodule] = {}
        if precondition not in self._modules[module][submodule]:
            self._modules[module][submodule][precondition] = []

        # 防御性清理：去除步骤和预期中已有的编号，避免与生成器自动编号重复
        clean_steps = [self._strip_number(s) for s in steps]
        clean_expected = [self._strip_number(e) for e in expected]

        direction = detect_direction(case_name)
        self._modules[module][submodule][precondition].append({
            'name': case_name,
            'direction': direction,
            'steps': clean_steps,
            'expected': clean_expected,
        })

    def _build_xml_tree(self) -> list:
        """构建 XMind XML 树结构（旧版兼容格式）"""
        module_topics = []
        for module_name, submodules in self._modules.items():
            submodule_topics = []
            for submodule_name, preconditions in submodules.items():
                precondition_topics = []
                for precond_text, cases in preconditions.items():
                    case_topics = []
                    for case in cases:
                        # 构建操作步骤和预期结果子节点
                        # 每个步骤为独立 topic，标题 "N. step_text"，预期作为其子节点
                        step_children = []
                        for i, (step, exp) in enumerate(
                            zip(case['steps'], case['expected'])
                        ):
                            step_children.append((
                                f'{i+1}. {step}',
                                [(f'{i+1}. {exp}',)]
                            ))
                        case_topics.append((
                            f'\U0001f4dd [用例名称] {case["name"]}',
                            step_children
                        ))
                    precondition_topics.append((
                        f'\U0001f527 [前置条件] {precond_text}',
                        case_topics
                    ))
                submodule_topics.append((
                    f'\U0001f4e6 [子模块] {submodule_name}',
                    precondition_topics
                ))
            module_topics.append((
                f'\U0001f4e6 [模块] {module_name}',
                submodule_topics
            ))
        return module_topics

    def save_xml(self, output_path: str = None) -> str:
        """保存为旧版 XMind XML 格式 (.xmind)"""
        if output_path is None:
            output_dir = PROJECT_ROOT / 'output' / self.requirement_name / 'xminds'
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f'{self.requirement_name}.xmind'

        NS = 'urn:xmind:xmap:xmlns:content:2.0'
        ET.register_namespace('', NS)
        for prefix, uri in [
            ('fo', 'http://www.w3.org/1999/XSL/Format'),
            ('svg', 'http://www.w3.org/2000/svg'),
            ('xhtml', 'http://www.w3.org/1999/xhtml'),
            ('xlink', 'http://www.w3.org/1999/xlink'),
        ]:
            ET.register_namespace(prefix, uri)

        content = ET.Element(f'{{{NS}}}xmap-content', {'version': '2.0'})
        sheet = ET.SubElement(content, f'{{{NS}}}sheet', {
            'id': uuid.uuid4().hex[:28],
            'title': self.requirement_name,
        })

        module_tree = self._build_xml_tree()
        root_topic = _make_topic_xml(
            f'\U0001f4e6 [模块] {self.requirement_name}',
            module_tree
        )
        sheet.append(root_topic)

        content_xml = ET.tostring(content, encoding='unicode')
        content_xml = '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n' + content_xml

        meta_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
                    '<meta xmlns="urn:xmind:xmap:xmlns:meta:2.0" version="2.0"/>')
        manifest_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
            '<manifest xmlns="urn:xmind:xmap:xmlns:manifest:2.0">'
            '<file-entry full-path="content.xml" media-type="text/xml"/>'
            '<file-entry full-path="meta.xml" media-type="text/xml"/>'
            '</manifest>'
        )

        output_path = Path(output_path)
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('content.xml', content_xml.encode('utf-8'))
            zf.writestr('meta.xml', meta_xml.encode('utf-8'))
            zf.writestr('META-INF/manifest.xml', manifest_xml.encode('utf-8'))

        return str(output_path)

    def save_json(self, output_path: str = None) -> str:
        """保存为 XMind 2020+ JSON 格式 (.xmind)"""
        if output_path is None:
            output_dir = PROJECT_ROOT / 'output' / self.requirement_name / 'xminds'
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f'{self.requirement_name}.xmind'

        def make_node(title, children=None):
            n = {'id': uuid.uuid4().hex[:28], 'title': title}
            if children:
                n['children'] = {'attached': children}
            return n

        def build_case_node(case):
            steps = case['steps']
            expected = case['expected']
            children = []
            for i, (s, e) in enumerate(zip(steps, expected)):
                step_node = make_node(f'{i+1}. {s}', [
                    make_node(f'{i+1}. {e}')
                ])
                children.append(step_node)
            return make_node(f'\U0001f4dd [用例名称] {case["name"]}', children)

        module_nodes = []
        for module_name, submodules in self._modules.items():
            submodule_nodes = []
            for submodule_name, preconditions in submodules.items():
                precond_nodes = []
                for precond_text, cases in preconditions.items():
                    case_nodes = [build_case_node(c) for c in cases]
                    precond_nodes.append(
                        make_node(f'\U0001f527 [前置条件] {precond_text}', case_nodes)
                    )
                submodule_nodes.append(
                    make_node(f'\U0001f4e6 [子模块] {submodule_name}', precond_nodes)
                )
            module_nodes.append(
                make_node(f'\U0001f4e6 [模块] {module_name}', submodule_nodes)
            )

        root = make_node(f'\U0001f4e6 [模块] {self.requirement_name}', module_nodes)

        content = [{
            'id': uuid.uuid4().hex[:28],
            'title': self.requirement_name,
            'rootTopic': root,
        }]

        output_path = Path(output_path)
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('content.json', json.dumps(content, ensure_ascii=False, indent=2))
            zf.writestr('metadata.json', json.dumps({
                'dataStructureVersion': '3',
                'layoutEngineVersion': '5',
                'creator': {'name': 'AI Test Framework', 'version': '2.0'}
            }))

        return str(output_path)

    @property
    def stats(self) -> dict:
        """返回统计信息"""
        total = 0
        forward = 0
        reverse = 0
        module_count = len(self._modules)
        submodule_count = 0
        precond_count = 0

        for submodules in self._modules.values():
            submodule_count += len(submodules)
            for preconditions in submodules.values():
                precond_count += len(preconditions)
                for cases in preconditions.values():
                    for c in cases:
                        total += 1
                        if c['direction'] == '正向':
                            forward += 1
                        else:
                            reverse += 1

        return {
            'modules': module_count,
            'submodules': submodule_count,
            'preconditions': precond_count,
            'total_cases': total,
            'forward': forward,
            'reverse': reverse,
        }


# ── 示例用法 ─────────────────────────────────────────────────
if __name__ == '__main__':
    # 示例：构建一个简单的 XMind
    builder = XMindBuilder('示例需求')
    builder.add_case(
        module='示例模块',
        submodule='示例子模块',
        precondition='用户已登录',
        case_name='示例子模块-正常操作成功',
        steps=['进入页面', '点击操作按钮'],
        expected=['页面正常展示', '操作成功提示']
    )
    builder.add_case(
        module='示例模块',
        submodule='示例子模块',
        precondition='用户已登录',
        case_name='示例子模块-网络断开操作失败',
        steps=['断开网络', '点击操作按钮'],
        expected=['网络断开', 'toast提示网络异常']
    )
    builder.add_case(
        module='示例模块',
        submodule='示例子模块',
        precondition='无',
        case_name='示例子模块-UI验证',
        steps=['进入页面查看布局'],
        expected=['布局与设计稿一致']
    )

    path = builder.save_json()
    print(f'XMind (JSON) saved to: {path}')
    stats = builder.stats
    print(f'Statistics: {stats["total_cases"]} cases '
          f'(正向{stats["forward"]} / 反向{stats["reverse"]}), '
          f'{stats["modules"]} modules, {stats["submodules"]} submodules')
