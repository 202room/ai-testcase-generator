"""
XMind 结构校验器 (v2 规范)
===========================
按照 suggestion-rules.md 维度A 的 XM-A1~A10 检查清单，校验 XMind 文件结构。

用法:
    python scripts/validate_xmind.py <xmind_path>
    python scripts/validate_xmind.py <xmind_path> --verbose
"""

import zipfile
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

# ── 项目根目录 ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ── v2 合法标记 ─────────────────────────────────────────────
VALID_MARKERS = ['📦 [模块]', '📦 [子模块]', '🔧 [前置条件]', '📝 [用例名称]']

# ── 反向关键词 ──────────────────────────────────────────────
REVERSE_KEYWORDS = [
    '失败', '异常', '超时', '边界', '不可', '未', '无效',
    '错误', '空', '不存在', '已过期', '无法', '不允许', '拒绝'
]


class XMindValidator:
    """XMind 结构校验器"""

    def __init__(self, xmind_path: str):
        self.xmind_path = Path(xmind_path)
        self.errors = []
        self.warnings = []
        self.stats = {}
        self._tree = None  # parsed structure

    # ── 加载 ──────────────────────────────────────────────

    def load(self):
        """加载 XMind 文件，返回内部树结构"""
        with zipfile.ZipFile(self.xmind_path, 'r') as zf:
            if 'content.json' in zf.namelist():
                return self._load_json(zf)
            elif 'content.xml' in zf.namelist():
                return self._load_xml(zf)
            else:
                raise ValueError(f'无法识别的 XMind 格式: {self.xmind_path}')

    def _load_json(self, zf):
        with zf.open('content.json') as f:
            content = json.load(f)
        return content[0]['rootTopic']

    def _load_xml(self, zf):
        NS = 'urn:xmind:xmap:xmlns:content:2.0'
        with zf.open('content.xml') as f:
            tree = ET.parse(f)
        root = tree.getroot()
        sheet = root.find(f'{{{NS}}}sheet')
        root_topic = sheet.find(f'{{{NS}}}topic')
        # Convert to dict-like structure for uniform access
        return self._xml_to_dict(root_topic, NS)

    def _xml_to_dict(self, topic, NS) -> dict:
        title_el = topic.find(f'{{{NS}}}title')
        title = title_el.text if title_el is not None and title_el.text else ''
        children = []
        children_el = topic.find(f'{{{NS}}}children')
        if children_el is not None:
            topics_el = children_el.find(f'{{{NS}}}topics')
            if topics_el is not None:
                for child in topics_el.findall(f'{{{NS}}}topic'):
                    children.append(self._xml_to_dict(child, NS))
        return {'title': title, 'children': children}

    # ── 遍历工具 ──────────────────────────────────────────

    def _get_children(self, node):
        if isinstance(node.get('children'), dict):
            return node['children'].get('attached', [])
        if isinstance(node.get('children'), list):
            return node['children']
        return []

    def _walk(self, node, fn, depth=0):
        """深度优先遍历，对每个节点执行 fn(node, depth)"""
        fn(node, depth)
        for child in self._get_children(node):
            self._walk(child, fn, depth + 1)

    # ── 校验逻辑 ──────────────────────────────────────────

    def validate(self):
        self._tree = self.load()
        self._collect_stats()
        self._check_xm_a1()   # 每个📦[模块]下至少有一个📦[子模块]
        self._check_xm_a2()   # 每个📦[子模块]下至少有一个🔧[前置条件]
        self._check_xm_a3()   # 每个🔧[前置条件]下至少有一个📝[用例名称]
        self._check_xm_a4()   # 每个📝[用例名称]下有步骤和预期
        self._check_xm_a5()   # 操作步骤和预期结果条数相等
        self._check_xm_a6()   # 没有自造标记
        self._check_xm_a7()   # 子模块名称与需求对应（轻量检查）
        self._check_xm_a8()   # 同一测试点不重复出现
        self._check_xm_a9()   # 子模块粒度适中
        self._check_xm_a10()  # 前置条件分支独立
        return len(self.errors) == 0

    def _collect_stats(self):
        stats = {'modules': 0, 'submodules': 0, 'preconditions': 0,
                 'cases': 0, 'forward': 0, 'reverse': 0}
        case_names = []

        def count(node, _d):
            t = node.get('title', '')
            if '📦 [模块]' in t:
                # 避免根节点被重复计数（根节点也可能是📦[模块]）
                stats['modules'] += 1
            if '📦 [子模块]' in t:
                stats['submodules'] += 1
            if '🔧 [前置条件]' in t:
                stats['preconditions'] += 1
            if '📝 [用例名称]' in t:
                stats['cases'] += 1
                case_name = self._extract_marker(t, '📝 [用例名称]')
                case_names.append(case_name)
                if any(kw in case_name for kw in REVERSE_KEYWORDS):
                    stats['reverse'] += 1
                else:
                    stats['forward'] += 1

        self._walk(self._tree, count)
        self.stats = stats
        self._case_names = case_names

    def _extract_marker(self, title, marker):
        idx = title.find(marker)
        return title[idx + len(marker):].strip() if idx >= 0 else title

    def _check_xm_a1(self):
        """每个📦[模块]下至少有一个📦[子模块]"""
        for node in self._get_children(self._tree):
            t = node.get('title', '')
            if '📦 [模块]' in t:
                has_sub = any('📦 [子模块]' in c.get('title', '')
                              for c in self._get_children(node))
                if not has_sub:
                    self.errors.append(
                        f'XM-A1: 📦[模块] "{t}" 下没有 📦[子模块]'
                    )

    def _check_xm_a2(self):
        """每个📦[子模块]下至少有一个🔧[前置条件]"""
        def check(node, _d):
            t = node.get('title', '')
            if '📦 [子模块]' in t:
                children = self._get_children(node)
                has_precond = any('🔧 [前置条件]' in c.get('title', '')
                                  for c in children)
                if not has_precond:
                    self.errors.append(
                        f'XM-A2: 📦[子模块] "{t}" 下没有 🔧[前置条件]'
                    )
        self._walk(self._tree, check)

    def _check_xm_a3(self):
        """每个🔧[前置条件]下至少有一个📝[用例名称]"""
        def check(node, _d):
            t = node.get('title', '')
            if '🔧 [前置条件]' in t:
                children = self._get_children(node)
                has_case = any('📝 [用例名称]' in c.get('title', '')
                               for c in children)
                if not has_case:
                    self.errors.append(
                        f'XM-A3: 🔧[前置条件] "{t[:60]}" 下没有 📝[用例名称]'
                    )
        self._walk(self._tree, check)

    def _check_xm_a4(self):
        """每个📝[用例名称]下有步骤和预期，且条数一致"""
        def check(node, _d):
            t = node.get('title', '')
            if '📝 [用例名称]' in t:
                children = self._get_children(node)
                # 步骤节点：标题匹配 "N. text" 格式
                step_count = 0
                exp_count = 0
                for child in children:
                    ct = child.get('title', '')
                    if re.match(r'^\d+\.\s+', ct):
                        step_count += 1
                        # 预期是步骤的子节点
                        for sub in self._get_children(child):
                            st = sub.get('title', '')
                            if re.match(r'^\d+\.\s+', st):
                                exp_count += 1
                if step_count == 0:
                    self.errors.append(
                        f'XM-A4: 📝[用例名称] "{t[:60]}" 下没有操作步骤'
                    )
        self._walk(self._tree, check)

    def _check_xm_a5(self):
        """操作步骤和预期结果条目数相等"""
        def check(node, _d):
            t = node.get('title', '')
            if '📝 [用例名称]' in t:
                children = self._get_children(node)
                step_count = 0
                exp_count = 0
                for child in children:
                    ct = child.get('title', '')
                    if re.match(r'^\d+\.\s+', ct):
                        step_count += 1
                        for sub in self._get_children(child):
                            st = sub.get('title', '')
                            if re.match(r'^\d+\.\s+', st):
                                exp_count += 1
                if step_count != exp_count and step_count > 0:
                    self.errors.append(
                        f'XM-A5: 📝[用例名称] "{t[:60]}" 步骤({step_count})≠预期({exp_count})'
                    )
        self._walk(self._tree, check)

    def _check_xm_a6(self):
        """没有自造标记"""
        def check(node, _d):
            t = node.get('title', '')
            # 检查是否包含类似 [xxx] 的标记但不是合法标记
            bracket_match = re.search(r'\[(.+?)\]', t)
            if bracket_match:
                full_marker = t[:t.index(']')+1] if ']' in t else ''
                # 允许带有合法emoji前缀的标记
                if any(t.startswith(m) for m in [
                    '📦 [模块]', '📦 [子模块]', '🔧 [前置条件]',
                    '📝 [用例名称]', '📋', '✅'
                ]):
                    return
                if re.match(r'^\d+\.\s+', t):
                    return  # 步骤/预期编号
                # 裸 [xxx] 标记无合法 emoji 前缀
                if full_marker and re.match(r'^\[.+\]', t):
                    self.warnings.append(
                        f'XM-A6: 节点 "{t[:60]}" 可能使用了非标准标记'
                    )
        self._walk(self._tree, check)

    def _check_xm_a7(self):
        """子模块名称与统计一致性（轻量检查)"""
        submodule_names = []
        def collect(node, _d):
            t = node.get('title', '')
            if '📦 [子模块]' in t:
                name = self._extract_marker(t, '📦 [子模块]')
                if not name:
                    self.warnings.append(
                        f'XM-A7: 📦[子模块] 节点名称为空'
                    )
                submodule_names.append(name)
        self._walk(self._tree, collect)
        if not submodule_names:
            self.warnings.append('XM-A7: 未找到任何📦[子模块]节点')

    def _check_xm_a8(self):
        """同一测试点不在多个📦[子模块]下重复出现"""
        from collections import Counter
        dupes = [n for n, c in Counter(self._case_names).items() if c > 1]
        for d in dupes:
            self.errors.append(
                f'XM-A8: 用例名称 "{d[:60]}" 重复出现'
            )

    def _check_xm_a9(self):
        """子模块粒度适中"""
        def count_cases_under(node):
            cnt = 0
            def count(n, _d):
                nonlocal cnt
                if '📝 [用例名称]' in n.get('title', ''):
                    cnt += 1
            self._walk(node, count)
            return cnt

        def check(node, _d):
            t = node.get('title', '')
            if '📦 [子模块]' in t:
                n = count_cases_under(node)
                name = self._extract_marker(t, '📦 [子模块]')
                if n == 0:
                    self.warnings.append(
                        f'XM-A9: 📦[子模块] "{name}" 用例数为0'
                    )
                if n > 30:
                    self.warnings.append(
                        f'XM-A9: 📦[子模块] "{name}" 有{n}条用例，粒度可能过粗'
                    )
        self._walk(self._tree, check)

    def _check_xm_a10(self):
        """不同前置条件产生独立用例分支"""
        def check(node, _d):
            t = node.get('title', '')
            if '📦 [子模块]' in t:
                preconds = []
                for child in self._get_children(node):
                    ct = child.get('title', '')
                    if '🔧 [前置条件]' in ct:
                        pre_text = self._extract_marker(ct, '🔧 [前置条件]')
                        case_count = sum(
                            1 for c in self._get_children(child)
                            if '📝 [用例名称]' in c.get('title', '')
                        )
                        preconds.append((pre_text, case_count))
                # 检查是否有前置条件内容相同但产生了不同分支
                pre_texts = [p[0] for p in preconds]
                if len(pre_texts) != len(set(pre_texts)):
                    self.warnings.append(
                        f'XM-A10: 📦[子模块] "{self._extract_marker(t, "📦 [子模块]")}" '
                        f'存在重复的前置条件分组'
                    )
        self._walk(self._tree, check)

    # ── 报告 ──────────────────────────────────────────────

    def report(self, verbose=False):
        """输出校验报告"""
        checks = [
            ('XM-A1', '每个📦[模块]下至少有一个📦[子模块]'),
            ('XM-A2', '每个📦[子模块]下至少有一个🔧[前置条件]'),
            ('XM-A3', '每个🔧[前置条件]下至少有一个📝[用例名称]'),
            ('XM-A4', '每个📝[用例名称]下有操作步骤'),
            ('XM-A5', '操作步骤和预期结果条数相等'),
            ('XM-A6', '没有自造标记'),
            ('XM-A7', '子模块名称存在'),
            ('XM-A8', '无重复用例'),
            ('XM-A9', '子模块粒度适中'),
            ('XM-A10', '前置条件分支独立'),
        ]

        print('=' * 60)
        print('📋 XMIND 校验报告')
        print(f'文件: {self.xmind_path}')
        print('=' * 60)

        print(f'\n### 统计摘要')
        for k, v in self.stats.items():
            print(f'  {k}: {v}')

        print(f'\n### 维度A：约束规范性检查')
        all_pass = True
        for check_id, desc in checks:
            has_error = any(check_id in e for e in self.errors)
            has_warning = any(check_id in w for w in self.warnings)
            if has_error:
                status = '❌ 不通过'
                all_pass = False
            elif has_warning:
                status = '⚠️ 警告'
                if verbose:
                    all_pass = False
            else:
                status = '✅ 通过'
            print(f'  {check_id} | {status} | {desc}')

        if self.errors:
            print(f'\n### 🔴 严重错误 ({len(self.errors)}):')
            for e in self.errors:
                print(f'  - {e}')

        if self.warnings:
            print(f'\n### 🟡 警告 ({len(self.warnings)}):')
            for w in self.warnings:
                print(f'  - {w}')

        if all_pass and not self.errors:
            print(f'\n### ✅ 校验全部通过')
        else:
            print(f'\n### ⚠️ 存在问题，需要修复')

        return all_pass and len(self.errors) == 0


# ── CLI ──────────────────────────────────────────────────────
if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('用法: python validate_xmind.py <xmind_path> [--verbose]')
        sys.exit(1)

    path = sys.argv[1]
    verbose = '--verbose' in sys.argv

    validator = XMindValidator(path)
    passed = validator.validate()
    validator.report(verbose=verbose)
    sys.exit(0 if passed else 1)
