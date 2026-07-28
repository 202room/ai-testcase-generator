"""
上下文管理器
============
负责：
1. 按阶段按需加载规则文件（不一次性全量加载）
2. 监控 token 用量，接近上限时自动压缩上下文
3. 极端情况下生成 handoff 交接文件
4. 构建每次 Claude API 调用的 system prompt
"""

import json
import time
from pathlib import Path
from typing import Optional

# ── 项目根目录 ──────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ── Token 估算常量 ─────────────────────────────────────────────
# Claude 模型大约 1 token ≈ 2.5 个中文字符 或 3 个英文字符
CHARS_PER_TOKEN = 2.5
# 安全阈值：上下文上限的 70%
CONTEXT_LIMIT = 200_000  # Claude 上下文窗口
SAFE_THRESHOLD = int(CONTEXT_LIMIT * 0.7)  # 140K tokens → 触发压缩
HANDOFF_THRESHOLD = int(CONTEXT_LIMIT * 0.85)  # 170K tokens → 触发 handoff
MAX_OUTPUT_TOKENS = 32_000  # Claude 最大输出

# ── 各阶段需要的规则文件 ───────────────────────────────────────
# 按 main-flow.md 定义的依赖关系，精确到每个阶段

STAGE_RULES = {
    "stage_0_init": [
        # 必选核心
        "rules/global/global-rules-master.md",
        "rules/global/2-workflow/main-flow.md",
        "rules/global/2-workflow/interaction-protocol.md",
        "rules/global/2-workflow/suggestion-rules.md",
        "rules/global/2-workflow/session-handoff-protocol.md",
        "rules/global/2-workflow/session-b-prompt.md",
        # 项目层入口
        "rules/project/project-rules-master.md",
        # 摘要文件（轻量级）
        "rules/project/project-knowledge-base/domestic/project-overview-summary.md",
        "rules/project/project-knowledge-base/domestic/module-tree-summary.md",
    ],
    "stage_0_5_module": [
        # 按需加载：由 AI 根据模块识别结果决定加载哪些原文文件
        # 这里列出可能需要的文件，实际加载由 workflow_engine 决定
        "rules/project/project-knowledge-base/domestic/module-tree.md",
        "rules/project/project-knowledge-base/domestic/project-overview.md",
    ],
    "stage_1_interpret": [
        "product-requirement/requirement-interpretation-rules.md",
        # 需求文档由上传路径动态注入
    ],
    "stage_2_xmind": [
        "rules/global/1-structure-spec/xmind-structure-spec.md",
        "rules/global/3-methodology/scenario-design-strategy.md",
        "rules/global/3-methodology/exception-library.md",
        "rules/global/3-methodology/method-selection-strategy.md",
        "rules/global/3-methodology/testcase-design-methods.md",
        "rules/global/4-templates/xmind-correct-template.md",
        "rules/global/4-templates/xmind-error-rules.md",
        "rules/project/project-knowledge-base/domestic/project-rules.md",
        "rules/project/project-features/device-differences.md",
        "rules/project/project-features/platform-differences.md",
        "rules/project/project-features/model-differences.md",
    ],
    "stage_2_1_validate": [
        # 校验规则在 suggestion-rules.md 的维度A 中，已加载
    ],
    "stage_2_5_suggest": [
        # 建议规则在 suggestion-rules.md 的维度B 中，已加载
    ],
    "stage_3_confirm": [
        # 无需额外规则
    ],
    "stage_3_5_handoff": [
        "rules/global/2-workflow/session-handoff-protocol.md",
    ],
    "stage_4_testcase": [
        "rules/global/1-structure-spec/testcase-structure-spec.md",
        "rules/global/1-structure-spec/xmind-structure-spec.md",
        "rules/global/4-templates/testcase-correct-template.md",
        "rules/global/4-templates/testcase-error-rules.md",
    ],
    "stage_4_1_validate": [
        # 校验规则在 suggestion-rules.md 的维度A 中，已加载
    ],
    "stage_4_5_suggest": [
        # 建议规则在 suggestion-rules.md 的维度B 中，已加载
    ],
    "stage_5_confirm": [
        # 无需额外规则
    ],
    "stage_6_evolve": [
        "rules/global/5-feedback-evolution/rule-extraction-strategy.md",
        "rules/global/5-feedback-evolution/xmind-correction-log.md",
        "rules/global/5-feedback-evolution/testcase-correction-log.md",
        "rules/global/5-feedback-evolution/framework-change-proposal.md",
    ],
}

# ── Session A / Session B 分界线 ───────────────────────────────
SESSION_A_STAGES = [
    "stage_0_init", "stage_0_5_module", "stage_1_interpret",
    "stage_2_xmind", "stage_2_1_validate", "stage_2_5_suggest",
    "stage_3_confirm", "stage_3_5_handoff"
]
SESSION_B_STAGES = [
    "stage_4_testcase", "stage_4_1_validate",
    "stage_4_5_suggest", "stage_5_confirm", "stage_6_evolve"
]

# Session B 精简加载清单（来自 session-handoff-protocol.md）
SESSION_B_RULES = [
    "rules/global/1-structure-spec/testcase-structure-spec.md",
    "rules/global/1-structure-spec/xmind-structure-spec.md",
    "rules/global/4-templates/testcase-correct-template.md",
    "rules/global/4-templates/testcase-error-rules.md",
    "rules/global/2-workflow/main-flow.md",
    "rules/global/2-workflow/interaction-protocol.md",
    "rules/global/2-workflow/suggestion-rules.md",
    "rules/global/5-feedback-evolution/testcase-correction-log.md",
    "rules/global/5-feedback-evolution/rule-extraction-strategy.md",
    "rules/global/5-feedback-evolution/framework-change-proposal.md",
]


class ContextManager:
    """上下文管理器"""

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.loaded_rules: dict[str, str] = {}  # path → content 缓存
        self._context_log: list[dict] = []  # 上下文使用记录
        self._is_session_b = False  # 是否已切换到 Session B 模式

    # ── 核心：按阶段加载规则 ──────────────────────────────────

    def load_stage_rules(self, stage: str,
                         extra_files: list[str] = None) -> str:
        """
        加载指定阶段需要的所有规则文件，拼接为 system prompt。

        返回拼接后的完整 system prompt 文本。
        """
        stage_key = self._normalize_stage(stage)
        file_paths = STAGE_RULES.get(stage_key, [])

        # Session B 模式下使用精简清单
        if self._is_session_b and stage_key in SESSION_B_STAGES:
            file_paths = SESSION_B_RULES

        if extra_files:
            file_paths = file_paths + extra_files

        parts = []
        for rel_path in file_paths:
            content = self._read_rule(rel_path)
            if content:
                parts.append(content)

        prompt = "\n\n---\n\n".join(parts)
        self._log_context_usage(stage, prompt)
        return prompt

    def load_requirement_doc(self, doc_path: str) -> str:
        """加载需求文档内容"""
        path = Path(doc_path)
        if not path.exists():
            path = PROJECT_ROOT / doc_path
        if path.exists():
            return path.read_text(encoding="utf-8")
        return ""

    def _read_rule(self, rel_path: str) -> str:
        """读取单个规则文件（带缓存）"""
        if rel_path in self.loaded_rules:
            return self.loaded_rules[rel_path]

        full_path = PROJECT_ROOT / rel_path
        if full_path.exists():
            content = full_path.read_text(encoding="utf-8")
            self.loaded_rules[rel_path] = content
            return content
        return ""

    # ── Token 估算 ──────────────────────────────────────────

    def estimate_tokens(self, text: str) -> int:
        """估算文本的 token 数量"""
        if not text:
            return 0
        # 简单估算：英文 + 中文混合
        chars = len(text)
        # 中文字符占比粗略估计
        chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
        other_chars = chars - chinese_chars
        return int(chinese_chars / 1.5 + other_chars / 3.5)

    def would_exceed_threshold(self, system_prompt: str,
                                user_message: str,
                                threshold: int = SAFE_THRESHOLD) -> bool:
        """预估是否会超过阈值"""
        total = (self.estimate_tokens(system_prompt) +
                 self.estimate_tokens(user_message) +
                 MAX_OUTPUT_TOKENS)
        return total > threshold

    def needs_compression(self, system_prompt: str,
                          user_message: str) -> bool:
        """是否需要触发上下文压缩"""
        return self.would_exceed_threshold(system_prompt, user_message,
                                           SAFE_THRESHOLD)

    def needs_handoff(self, system_prompt: str,
                      user_message: str) -> bool:
        """是否需要触发交接文件"""
        return self.would_exceed_threshold(system_prompt, user_message,
                                           HANDOFF_THRESHOLD)

    def should_switch_to_session_b(self, current_context_size: int) -> bool:
        """判断是否应该切换到 Session B 模式"""
        # 如果 XMind 阶段完成后上下文已经超过 70%，建议切 B
        return current_context_size > SAFE_THRESHOLD

    def switch_to_session_b(self):
        """切换到 Session B 精简模式"""
        self._is_session_b = True
        # 清除 A 阶段的规则缓存，强制重新加载 B 的规则
        self.loaded_rules.clear()

    # ── 上下文压缩 ──────────────────────────────────────────

    def build_compression_prompt(self, content_to_summarize: str) -> str:
        """
        构建上下文压缩的系统提示。
        告诉 Claude 将指定内容压缩为精简摘要。
        """
        return f"""你是一个上下文压缩助手。请将以下内容压缩为不超过 2000 字的摘要。

要求：
1. 保留所有关键的模块-子模块映射关系
2. 保留所有业务规则的核心约束条件
3. 保留所有已生成的 XMind 结构概要（模块名、子模块名、用例数量）
4. 保留所有用户已确认的决策和修改
5. 舍弃示例、模板引用、重复说明

以下是需要压缩的内容：

{content_to_summarize}

请输出压缩后的摘要："""

    def build_summary_injection(self, summary: str,
                                 original_label: str) -> str:
        """
        将压缩后的摘要包装为可注入上下文的格式。
        """
        return f"""
📋 **{original_label} 的上下文摘要**（以下为压缩版，原始内容已存档）：

{summary}

---
⚠️ 以上为压缩上下文。如需原始详细内容，可查看输出目录中的 handoff 文件。
"""

    # ── 交接文件 ────────────────────────────────────────────

    def generate_handoff(self,
                         requirement_name: str,
                         xmind_path: str,
                         module_map: dict,
                         business_rules: str,
                         exception_conventions: str,
                         suggestions_applied: list[str],
                         suggestions_rejected: list[str],
                         user_modifications: str,
                         special_notes: list[str]) -> str:
        """
        生成 Session A → B 交接文件。
        完全遵顐 session-handoff-protocol.md 的模板。
        """
        # 构建模块-子模块映射表
        map_rows = []
        for module, submodules in module_map.items():
            sub_str = ", ".join(submodules)
            map_rows.append(f"| {module} | {sub_str} | — |")

        map_table = "\n".join(map_rows) if map_rows else "| — | — | — |"

        adopted = "\n  - ".join(suggestions_applied) if suggestions_applied else "无"
        rejected = "\n  - ".join(suggestions_rejected) if suggestions_rejected else "无"
        modifications = user_modifications or "无"
        notes = "\n- ".join(special_notes) if special_notes else "无"

        handoff_content = f"""# XMind → Excel 交接文件

## 元数据
- 需求名称：{requirement_name}
- XMind 文件路径：{xmind_path}
- XMind 校验结果：PASSED（Stage 2.1）
- 建议补充状态：
  - 采纳：{adopted}
  - 拒绝：{rejected}
- 用户修改（Stage 3）：{modifications}

## 模块-子模块映射
| 模块 (📦) | 子模块 (📦) | 用例数（正向/反向） |
|-----------|------------|-------------------|
{map_table}

## 适用业务规则
{business_rules}

## 适用异常约定
{exception_conventions}

## Excel 生成注意事项
- {notes}
"""

        # 写入交接文件
        output_dir = PROJECT_ROOT / "output" / requirement_name
        output_dir.mkdir(parents=True, exist_ok=True)
        handoff_path = output_dir / "xmind_handoff.md"
        handoff_path.write_text(handoff_content, encoding="utf-8")

        return str(handoff_path)

    # ── 构建 System Prompt ──────────────────────────────────

    def build_system_prompt(self, stage: str,
                            requirement_doc_path: str = None,
                            handoff_path: str = None,
                            context_summary: str = None,
                            extra_instructions: str = None) -> str:
        """
        为指定阶段构建完整的 system prompt。

        包含：
        1. 该阶段需要的规则文件
        2. 需求文档内容（如有）
        3. 交接文件内容（Session B 模式）
        4. 上下文压缩摘要（如触发过压缩）
        """
        rules_content = self.load_stage_rules(stage)

        # Session B 模式下，交接文件是核心
        if self._is_session_b and handoff_path:
            handoff_content = Path(handoff_path).read_text(encoding="utf-8")
            rules_content = handoff_content + "\n\n---\n\n" + rules_content

        # 注入上下文摘要
        if context_summary:
            rules_content = context_summary + "\n\n---\n\n" + rules_content

        # 构建完整 system prompt
        system_prompt = f"""{rules_content}

---
## 当前阶段：{stage}

{extra_instructions or ''}

## 核心约束（必须遵守）
1. 严格按照以上规则文件执行当前阶段的任务
2. XMind 使用 6 层结构：📦[模块]→📦[子模块]→🔧[前置条件]→📝[用例名称]→📋操作步骤→✅预期结果
3. 测试方向从用例名称关键词自动判断（含失败/异常/超时/边界/不存在/无效/错误等→反向）
4. Excel 使用 8 列格式：用例编号|功能模块|子模块|测试方向|用例标题|预置条件|操作步骤|预期结果
5. 所有文件写入 output/ 目录
6. 签名语：🤙 若有项目体验性问题或建议，可以call刘超杰，如有余力，定为您服务
"""

        return system_prompt

    def build_user_message(self, stage: str,
                           requirement_content: str = "",
                           requirement_doc_path: str = "",
                           xmind_path: str = "",
                           suggestions_decision: str = "",
                           previous_output: str = "") -> str:
        """
        为指定阶段构建 user message。
        """
        messages = {
            "stage_0_init": f"请加载框架规则文件，准备开始工作。需求文档路径：{requirement_doc_path}",
            "stage_1_interpret": f"""请解读以下需求文档，输出结构化的功能模块→子模块层级和功能点清单。

需求文档内容：
---
{requirement_content}
---

如果有模糊点，请列出问题。如果没有模糊点，直接输出功能点清单。""",

            "stage_2_xmind": f"""请根据阶段1的需求解读结果，生成 XMind 思维导图。

已解读的功能点清单：
---
{previous_output}
---

请使用 scripts/gen_xmind.py 的 XMindBuilder 生成 XMind 文件。
输出文件到 output/{{需求名称}}/xminds/ 目录。
对话中仅告知文件保存路径和统计摘要，不要输出完整内容。""",

            "stage_2_1_validate": f"""请对刚生成的 XMind 文件执行维度A校验。
按照 suggestion-rules.md 中的 XM-A1~A10 检查清单逐条校验。
{previous_output}

请输出校验报告，如有不通过项请自动修复。""",

            "stage_2_5_suggest": """请对 XMind 执行维度B检查（需求完整性）。
列出建议补充的测试场景。
按结构化格式输出每条建议。""",

            "stage_4_testcase": f"""请根据确认的 XMind 文件生成测试用例 Excel。
XMind 文件路径：{xmind_path}

请使用 scripts/gen_testcases.py 生成 8 列格式的 Excel 文件。
对话中仅告知文件保存路径和统计摘要。""",

            "stage_4_1_validate": f"""请对刚生成的测试用例执行维度A校验。
按照 suggestion-rules.md 中的 TC-A1~A16 检查清单逐条校验。
{previous_output}

请输出校验报告，如有不通过项请自动修复。""",

            "stage_4_5_suggest": """请对测试用例执行维度B检查（需求完整性）。
列出建议补充的测试用例。
按结构化格式输出每条建议。""",

            "stage_6_evolve": f"""请执行阶段6（事后提炼）。
检查修正日志中是否有同类修改累计≥3次的模式。
{previous_output}

如果有可提炼的规则，输出建议。如果没有，标注"无需提炼"。""",
        }

        return messages.get(stage, f"请执行阶段：{stage}\n\n{previous_output}")

    # ── 内部工具 ────────────────────────────────────────────

    def _normalize_stage(self, stage: str) -> str:
        """标准化阶段名称"""
        # 支持多种输入格式
        mapping = {
            "0": "stage_0_init",
            "0.5": "stage_0_5_module",
            "1": "stage_1_interpret",
            "2": "stage_2_xmind",
            "2.1": "stage_2_1_validate",
            "2.5": "stage_2_5_suggest",
            "3": "stage_3_confirm",
            "3.5": "stage_3_5_handoff",
            "4": "stage_4_testcase",
            "4.1": "stage_4_1_validate",
            "4.5": "stage_4_5_suggest",
            "5": "stage_5_confirm",
            "6": "stage_6_evolve",
        }
        # 已经是标准格式就直接返回
        if stage.startswith("stage_"):
            return stage
        return mapping.get(stage, stage)

    def _log_context_usage(self, stage: str, content: str):
        """记录上下文使用情况"""
        tokens = self.estimate_tokens(content)
        self._context_log.append({
            "stage": stage,
            "tokens": tokens,
            "timestamp": time.time(),
        })

    @property
    def total_tokens_used(self) -> int:
        """累计使用的 token 数（估算）"""
        return sum(entry["tokens"] for entry in self._context_log)

    @property
    def context_log(self) -> list[dict]:
        return list(self._context_log)

    def reset(self):
        """重置上下文（新任务开始时调用）"""
        self.loaded_rules.clear()
        self._context_log.clear()
        self._is_session_b = False
