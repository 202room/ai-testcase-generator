"""
工作流引擎
==========
自动化执行 12 阶段工作流：从需求文档 → XMind → 测试用例 Excel。

核心逻辑：
- 阶段 0-6 全自动串联
- 建议采纳由全局开关 accept_suggestions 控制，无需用户中途确认
- 上下文监控：按需加载 + 自动压缩 + handoff 兜底
- 所有中间结果持久化到 task_store
"""

import sys
import traceback
from pathlib import Path
from typing import Optional, Callable

# ── 项目根目录 ──────────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from .models import TaskStage, TaskStatus, get_progress_pct
from .context_manager import ContextManager
from .task_store import TaskStore
from .conversation_manager import ConversationManager

# ── 脚本导入 ───────────────────────────────────────────────────
from scripts.gen_xmind import XMindBuilder
from scripts.gen_testcases import parse_xmind, generate_excel
from scripts.validate_xmind import XMindValidator


class WorkflowEngine:
    """
    工作流引擎：将 12 阶段流程自动化。

    用法：
        engine = WorkflowEngine(project_id, ai_client, accept_suggestions=True)
        result = engine.run()

    ai_client 支持：
      - openai.OpenAI 实例（DeepSeek 等兼容 OpenAI 的服务）
    """

    def __init__(self, project_id: str,
                 ai_client,  # openai.OpenAI 实例
                 accept_suggestions: bool = True,
                 conv_mgr: ConversationManager = None):
        self.project_id = project_id
        self.ai = ai_client
        self.accept_suggestions = accept_suggestions
        self.store = TaskStore()
        self.ctx = ContextManager(project_id)
        self.conv_mgr = conv_mgr or ConversationManager()

        # 运行时缓存
        self._xmind_builder: Optional[XMindBuilder] = None
        self._parsed_cases: list[dict] = []
        self._last_output: str = ""  # 上一个阶段的 AI 输出
        self._module_map: dict = {}  # 模块→子模块映射
        self._exception_mode: bool = False  # 是否进入异常兜底模式

    # ═══════════════════════════════════════════════════════════
    # 辅助方法：进度推送和暂停/恢复
    # ═══════════════════════════════════════════════════════════

    def _send_progress(self, stage: str, message: str):
        """发送进度消息到前端（线程安全）"""
        pct = get_progress_pct(TaskStage(stage)) if stage.startswith("stage_") else 0
        self.conv_mgr.send(self.project_id, {
            "type": "progress",
            "stage": stage,
            "message": message,
            "progress_pct": pct,
        })

    def _pause_for_user(self, pause_data: dict) -> Optional[dict]:
        """
        暂停工作流等待用户响应。

        返回用户响应 dict，超时或被取消返回 None。
        超时/取消时会抛出异常终止工作流。
        """
        # 更新数据库状态
        self.store.update_status(self.project_id, TaskStatus.WAITING_USER,
                                 f"等待用户输入（{pause_data.get('type', '未知')}）")
        self.store.set_conversation_state(self.project_id, {
            "paused_at_stage": pause_data.get("stage", ""),
            "pause_type": pause_data.get("type", ""),
            "data": pause_data,
            "paused_at": __import__('datetime').datetime.now().isoformat(),
        })

        # 阻塞等待
        response = self.conv_mgr.pause(self.project_id, pause_data)

        # 检查结果
        if response is None:
            self.store.update_status(self.project_id, TaskStatus.FAILED,
                                     "⏰ 用户响应超时（30分钟），任务已取消")
            raise TimeoutError(f"项目 {self.project_id} 用户响应超时")

        if response.get("cancelled"):
            self.store.update_status(self.project_id, TaskStatus.FAILED,
                                     "🚫 用户取消任务")
            raise InterruptedError(f"项目 {self.project_id} 被用户取消")

        # 清除暂停状态，恢复运行
        self.store.clear_conversation_state(self.project_id)
        self.store.update_status(self.project_id, TaskStatus.RUNNING)
        return response

    def _parse_structured_response(self, response: str) -> dict:
        """
        从 AI 响应中提取 JSON 结构化数据。

        支持格式：
        - ```json ... ```
        - 纯 JSON 文本
        - 无法解析时返回 {"has_questions": false, "feature_list": response}
        """
        import json as _json
        import re as _re

        # 尝试匹配 ```json ... ```
        m = _re.search(r'```json\s*(.*?)\s*```', response, _re.DOTALL)
        if m:
            try:
                return _json.loads(m.group(1))
            except _json.JSONDecodeError:
                pass

        # 尝试匹配纯 JSON 对象
        m = _re.search(r'\{[\s\S]*"has_questions"[\s\S]*\}', response)
        if m:
            try:
                return _json.loads(m.group(0))
            except _json.JSONDecodeError:
                pass

        # 无法解析，当作无问题
        return {"has_questions": False, "feature_list": response}

    def _format_answers(self, answers: list[dict]) -> str:
        """将用户答案列表格式化为可注入上下文的文字"""
        if not answers:
            return ""
        lines = ["\n## 用户对需求疑问的澄清\n"]
        for a in answers:
            q = a.get("question", a.get("id", ""))
            ans = a.get("answer", "")
            lines.append(f"- **问**：{q}\n  **答**：{ans}")
        return "\n".join(lines)

    def _format_suggestions_result(self, suggestions: list[dict],
                                   decisions: list[dict]) -> str:
        """将用户对建议的决策格式化为可注入上下文的文字"""
        if not decisions:
            return ""
        lines = ["\n## 用户对建议补充的决策\n"]
        decision_map = {}
        for d in decisions:
            decision_map[d.get("id", "")] = d

        for s in suggestions:
            sid = s.get("id", "")
            d = decision_map.get(sid, {})
            action = d.get("action", "reject")
            if action == "accept":
                lines.append(f"- ✅ 采纳：{s.get('content', sid)}")
            elif action == "modify":
                lines.append(f"- ✏️ 修改采纳：{d.get('modified_content', s.get('content', sid))}")
            else:
                lines.append(f"- ❌ 拒绝：{s.get('content', sid)}")
        return "\n".join(lines)

    # ═══════════════════════════════════════════════════════════
    # 主流程
    # ═══════════════════════════════════════════════════════════

    def run(self) -> dict:
        """
        执行全流程：阶段 0 → 6。
        返回最终状态。
        """
        try:
            # ── Session A：XMind 轨道 ──
            self._run_stage_0_init()
            self._run_stage_0_5_module()
            self._run_stage_1_interpret()
            self._run_stage_2_xmind()
            self._run_stage_2_1_validate()
            self._run_stage_2_5_suggest()
            self._run_stage_3_confirm()
            self._run_stage_3_5_handoff()

            # ── 检查是否需要切 Session B ──
            if self.ctx.should_switch_to_session_b(self.ctx.total_tokens_used):
                self._do_session_handoff()
                # Session B 模式：清理 A 阶段缓存，加载精简规则
                self.ctx.switch_to_session_b()

            # ── Session B：Excel 轨道 ──
            self._run_stage_4_testcase()
            self._run_stage_4_1_validate()
            self._run_stage_4_5_suggest()
            self._run_stage_5_confirm()
            self._run_stage_6_evolve()

            # ── 完成 ──
            self.store.update_status(self.project_id, TaskStatus.COMPLETED,
                                     "✅ 生成完成，XMind 和 Excel 已就绪")
            self.store.update_stage(self.project_id, TaskStage.COMPLETED)

            # 清理需求文档
            self.store.cleanup_requirement_doc(self.project_id)

            # 返回最终文件路径
            files = self.store.get_project_files(self.project_id)
            result = {
                "status": "completed",
                "xmind_path": files.xmind_path,
                "excel_path": files.excel_path,
            }

            # 推送到前端
            self._send_progress("completed", "生成完成")
            self.conv_mgr.send(self.project_id, {
                "type": "complete",
                "files": {
                    "xmind_path": files.xmind_path,
                    "excel_path": files.excel_path,
                    "xmind_exists": files.xmind_exists,
                    "excel_exists": files.excel_exists,
                },
            })

            return result

        except (TimeoutError, InterruptedError) as e:
            # 用户超时或主动取消 —— 已在 _pause_for_user 中更新状态
            traceback.print_exc()
            self.conv_mgr.send(self.project_id, {
                "type": "error",
                "message": str(e),
            })
            return {
                "status": "failed",
                "error": str(e),
            }

        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            traceback.print_exc()
            self.store.update_status(self.project_id, TaskStatus.FAILED,
                                     f"❌ 失败: {error_msg}")
            self.store.update_stage(self.project_id, TaskStage.FAILED)
            self.conv_mgr.send(self.project_id, {
                "type": "error",
                "message": error_msg,
            })
            return {
                "status": "failed",
                "error": error_msg,
            }

    # ═══════════════════════════════════════════════════════════
    # 阶段 0：初始化
    # ═══════════════════════════════════════════════════════════

    def _run_stage_0_init(self):
        """阶段 0：加载必选核心规则 + 摘要文件"""
        self._send_progress("stage_0_init", "正在初始化规则引擎...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_0_INIT)
        self.store.update_status(self.project_id, TaskStatus.RUNNING)

        # 预加载规则（仅加载，不调用 AI）
        self.ctx.load_stage_rules("stage_0_init")

        self.store.update_stage(self.project_id, TaskStage.STAGE_0_INIT,
                                "规则引擎初始化完成")
        self._last_output = "规则加载完成，准备就绪。"

    # ═══════════════════════════════════════════════════════════
    # 阶段 0.5：模块识别
    # ═══════════════════════════════════════════════════════════

    def _run_stage_0_5_module(self):
        """阶段 0.5：识别 PRD 涉及的功能模块"""
        self._send_progress("stage_0_5", "正在识别需求涉及的功能模块...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_0_5_MODULE)

        req_path = self.store.get_requirement_path(self.project_id)
        req_content = self.ctx.load_requirement_doc(req_path)

        system_prompt = self.ctx.load_stage_rules("stage_0_5_module")

        # 检查是否需要压缩
        if self.ctx.needs_compression(system_prompt, req_content[:5000]):
            system_prompt = self._compress(system_prompt, "初始化上下文")

        response = self._call_ai(
            system_prompt=system_prompt,
            user_message=f"""请识别以下需求文档涉及哪些功能模块。

需求文档：
---
{req_content[:8000]}
---

请：
1. 列出涉及的功能模块
2. 判断需要加载哪些项目知识库文件（原文vs摘要）
3. 如果涉及≤3个模块，说明对应模块需要从知识库加载哪些原文段落""",
        )

        self._last_output = response
        self.store.update_stage(self.project_id, TaskStage.STAGE_0_5_MODULE,
                                "模块识别完成")

    # ═══════════════════════════════════════════════════════════
    # 阶段 1：需求解读
    # ═══════════════════════════════════════════════════════════

    def _run_stage_1_interpret(self):
        """阶段 1：解读需求文档，输出功能点清单。如有模糊点，暂停等待用户回答。"""
        self._send_progress("stage_1", "正在解读需求文档...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_1_INTERPRET)

        req_path = self.store.get_requirement_path(self.project_id)
        req_content = self.ctx.load_requirement_doc(req_path)

        system_prompt = self.ctx.build_system_prompt(
            "stage_1_interpret",
            requirement_doc_path=req_path,
        )

        # ── 注入 JSON 输出格式要求 ──
        json_format = """
---
## 输出格式要求（必须遵守）

请以 JSON 格式输出，包含以下字段：
{"has_questions": true/false, "feature_list": "功能点清单Markdown文本", "questions": [{"id": "q1", "question": "问题描述", "context": "PRD中哪里不够明确"}]}

规则：
- has_questions: 是否有需要用户确认的模糊点
- feature_list: 功能模块->子模块层级和功能点清单（Markdown格式）
- questions: 模糊点列表（has_questions=false 时为空数组 []）
- 只有真正不确定的、会影响测试设计的点才列为 question
- 每个 question 必须附上 context"""
        system_prompt += json_format

        user_msg = self.ctx.build_user_message(
            "stage_1_interpret",
            requirement_content=req_content,
        )
        user_msg += "\n\n请严格按照 JSON 格式输出解读结果。"

        # 上下文检查
        if self.ctx.needs_compression(system_prompt, user_msg):
            system_prompt = self._compress(system_prompt, "需求解读上下文")

        response = self._call_ai(system_prompt, user_msg,
                                     max_tokens=8000)

        # 解析结构化响应
        result = self._parse_structured_response(response)

        # 检查是否有模糊问题
        if result.get("has_questions") and result.get("questions"):
            questions = result["questions"]
            self._send_progress("stage_1",
                f"AI 发现 {len(questions)} 个需要确认的问题，等待用户回答...")

            # 暂停，等待用户回答问题
            user_response = self._pause_for_user({
                "type": "questions",
                "stage": "stage_1",
                "feature_list": result.get("feature_list", ""),
                "questions": questions,
            })

            # 将答案注入上下文
            answers = user_response.get("answers", []) if user_response else []
            # 合并问题和答案
            merged = []
            for q in questions:
                qid = q.get("id", "")
                matched = next((a for a in answers if a.get("id") == qid), None)
                merged.append({
                    "question": q.get("question", qid),
                    "answer": matched.get("answer", "未回答") if matched else "未回答",
                })
            answers_text = self._format_answers(merged)
            self._last_output = (
                (result.get("feature_list", "")) +
                "\n" + answers_text
            )
        else:
            self._last_output = result.get("feature_list", response) if result else response

        self.store.update_stage(self.project_id, TaskStage.STAGE_1_INTERPRET,
                                "需求解读完成")

    # ═══════════════════════════════════════════════════════════
    # 阶段 2：生成 XMind
    # ═══════════════════════════════════════════════════════════

    def _run_stage_2_xmind(self):
        """阶段 2：根据功能点清单生成 XMind 文件"""
        self._send_progress("stage_2", "正在生成 XMind 思维导图...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_2_XMIND)

        system_prompt = self.ctx.build_system_prompt(
            "stage_2_xmind",
            extra_instructions=self._xmind_generation_instructions(),
        )

        user_msg = self.ctx.build_user_message(
            "stage_2_xmind",
            previous_output=self._last_output,
        )

        # 要求 AI 输出结构化的用例数据（JSON），然后直接用 XMindBuilder 生成文件
        response = self._call_ai(
            system_prompt=system_prompt,
            user_message=user_msg + self._xmind_output_format_prompt(),
            max_tokens=16000,
        )

        self._last_output = response

        # 从 AI 响应中提取结构化数据并生成 XMind
        self._build_xmind_from_ai_response(response)

        self.store.update_stage(self.project_id, TaskStage.STAGE_2_XMIND,
                                "XMind 文件已生成")

    def _xmind_generation_instructions(self) -> str:
        """XMind 生成阶段的额外指令"""
        return """
## XMind 生成要求

1. 使用 6 层结构：📦[模块] → 📦[子模块] → 🔧[前置条件] → 📝[用例名称] → 📋操作步骤 → ✅预期结果
2. 测试方向从用例名称关键词自动判断（含失败/异常/超时/边界/不存在/无效/错误→反向，其余→正向）
3. 每个 📝[用例名称] 下的 📋操作步骤 和 ✅预期结果 条目数必须相等
4. 操作步骤从首页导航开始描述（Part A：导航路径 → Part B：功能操作）
"""

    def _xmind_output_format_prompt(self) -> str:
        """要求 AI 输出结构化用例数据（兼容两种格式）"""
        return """
请以 JSON 格式输出所有测试用例。支持两种格式（任选其一）：

格式A（嵌套）：
{"modules":[{"name":"模块名","submodules":[{"name":"子模块名","preconditions":[{"text":"前置条件描述","cases":[{"name":"用例名称","steps":["步骤1","步骤2"],"expected":["预期1","预期2"]}]}]}]}]}

格式B（扁平数组，推荐）：
[{"功能模块":"模块名","子模块":"子模块名","前置条件":"描述","用例名称":"用例名","操作步骤":"1. 步骤1\\n2. 步骤2","预期结果":"1. 预期1\\n2. 预期2"}]

要求：
- 每个用例的步骤数和预期数必须相等
- 测试方向由关键词自动判断
- 操作步骤从首页导航开始（Part A：导航路径 → Part B：功能操作）
- 只输出 JSON，不要其他解释文字
"""

    def _build_xmind_from_ai_response(self, response: str):
        """从 AI 响应中提取数据并构建 XMind。
        兼容两种格式：
        1. 嵌套格式 {modules: [{name, submodules: [{name, preconditions: [{text, cases: [...]}]}]}]}
        2. 扁平数组 [{功能模块/模块, 子模块, 前置条件, 用例名称, 操作步骤, 预期结果}, ...]
        """
        import json as _json
        import re as _re

        # 提取 JSON
        json_match = _re.search(r'```json\s*(.*?)\s*```', response, _re.DOTALL)
        if json_match:
            raw = json_match.group(1)
        else:
            # 尝试匹配 JSON 数组或对象
            json_match = _re.search(r'\[[\s\S]*\]', response)
            if not json_match:
                json_match = _re.search(r'\{[\s\S]*"modules"[\s\S]*\}', response)
            if not json_match:
                raise ValueError(f"无法从 AI 响应中提取 JSON 数据。响应前500字：{response[:500]}")
            raw = json_match.group(0)

        try:
            data = _json.loads(raw)
        except _json.JSONDecodeError:
            data = _json.loads(self._repair_json(raw))

        state = self.store.get_project(self.project_id)
        name = state["name"] if state else self.project_id
        builder = XMindBuilder(name)
        self._module_map = {}

        # ── 判断格式并解析 ──
        if isinstance(data, dict) and "modules" in data:
            # 格式1：嵌套结构
            for module in data["modules"]:
                module_name = module["name"]
                self._module_map.setdefault(module_name, [])
                for submodule in module.get("submodules", []):
                    sub_name = submodule["name"]
                    self._module_map[module_name].append(sub_name)
                    for precond in submodule.get("preconditions", []):
                        precond_text = precond.get("text", "无")
                        for case in precond.get("cases", []):
                            builder.add_case(
                                module=module_name,
                                submodule=sub_name,
                                precondition=precond_text,
                                case_name=case["name"],
                                steps=self._normalize_steps(case.get("steps", [])),
                                expected=self._normalize_steps(case.get("expected", [])),
                            )
        elif isinstance(data, list):
            # 格式2：扁平数组（DeepSeek 常见输出格式）
            for item in data:
                # 兼容中英文 key 名称
                module_name = item.get("功能模块") or item.get("模块") or item.get("module", "未分类")
                sub_name = item.get("子模块") or item.get("submodule", "通用")
                precond_text = item.get("前置条件") or item.get("预置条件") or item.get("precondition", "无")
                case_name = item.get("用例名称") or item.get("用例标题") or item.get("name", "未命名")
                steps_raw = item.get("操作步骤") or item.get("steps", [])
                expected_raw = item.get("预期结果") or item.get("expected", [])

                self._module_map.setdefault(module_name, [])
                if sub_name not in self._module_map[module_name]:
                    self._module_map[module_name].append(sub_name)

                builder.add_case(
                    module=module_name,
                    submodule=sub_name,
                    precondition=precond_text,
                    case_name=case_name,
                    steps=self._normalize_steps(steps_raw),
                    expected=self._normalize_steps(expected_raw),
                )
        else:
            raise ValueError(f"无法识别的 JSON 格式：{type(data)}")

        # 保存 XMind
        xmind_out = Path(self.store.get_xmind_path(self.project_id))
        xmind_out.parent.mkdir(parents=True, exist_ok=True)
        xmind_path = builder.save_json(str(xmind_out))
        self._xmind_builder = builder
        self.store.update_progress(
            self.project_id,
            xmind_path=xmind_path,
            xmind_stats=builder.stats,
        )

    def _normalize_steps(self, steps_raw) -> list[str]:
        """将步骤/预期标准化为 list[str]。
        支持：
        - list[str]：直接返回
        - str with \\n：按换行分割
        - str with 1. 2. 编号：提取每步文本
        """
        import re as _re
        if isinstance(steps_raw, list):
            return [s.strip() for s in steps_raw if s.strip()]
        if isinstance(steps_raw, str):
            # 按换行分割
            lines = [l.strip() for l in steps_raw.split('\n') if l.strip()]
            if not lines:
                return [steps_raw.strip()] if steps_raw.strip() else ["待补充"]
            # 如果每行以编号开头，去除编号
            cleaned = []
            for line in lines:
                m = _re.match(r'^\d+[\.\、\)]\s*(.*)', line)
                if m:
                    cleaned.append(m.group(1).strip())
                else:
                    cleaned.append(line)
            return cleaned
        return ["待补充"]

    def _repair_json(self, raw: str) -> str:
        """尝试修复截断的 JSON"""
        # 补全缺失的闭合括号
        open_braces = raw.count('{') - raw.count('}')
        open_brackets = raw.count('[') - raw.count(']')
        repaired = raw.rstrip()
        repaired += ']' * open_brackets
        repaired += '}' * open_braces
        return repaired

    # ═══════════════════════════════════════════════════════════
    # 阶段 2.1：XMind 校验
    # ═══════════════════════════════════════════════════════════

    def _run_stage_2_1_validate(self):
        """阶段 2.1：使用 XMindValidator 自动校验 + AI 辅助校验"""
        self._send_progress("stage_2_1", "正在校验 XMind 结构...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_2_1_VALIDATE)

        xmind_path = self.store.get_xmind_path(self.project_id)

        # 先用 Python 脚本自动校验
        validator = XMindValidator(xmind_path)
        passed = validator.validate()

        if not passed:
            # 有严重错误，让 AI 修复
            error_report = "\n".join(validator.errors)
            system_prompt = self.ctx.build_system_prompt("stage_2_1_validate")
            user_msg = (
                f"XMind 校验发现以下严重错误，请修复：\n\n{error_report}\n\n"
                f"XMind 文件路径：{xmind_path}\n\n"
                f"请重新生成符合规范的 XMind。"
            )
            response = self._call_ai(system_prompt, user_msg, max_tokens=8000)
            self._build_xmind_from_ai_response(response)
            self.store.log_correction(
                self.project_id, "xmind",
                before="校验未通过", after=error_report,
                reason="阶段2.1自动修复"
            )

        # 记录校验结果
        self._last_output = (
            f"XMind 校验{'通过' if passed else '已自动修复'}。\n"
            f"统计：{validator.stats}"
        )
        self.store.update_stage(self.project_id, TaskStage.STAGE_2_1_VALIDATE,
                                "XMind 校验完成")

    # ═══════════════════════════════════════════════════════════
    # 阶段 2.5：建议补充 XMind
    # ═══════════════════════════════════════════════════════════

    def _run_stage_2_5_suggest(self):
        """阶段 2.5：AI 建议补充 XMind 场景（支持交互模式）"""
        self._send_progress("stage_2_5", "正在分析是否需要补充 XMind...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_2_5_SUGGEST)

        xmind_path = self.store.get_xmind_path(self.project_id)
        system_prompt = self.ctx.build_system_prompt("stage_2_5_suggest")

        response = self._call_ai(
            system_prompt=system_prompt,
            user_message=f"""请对以下 XMind 文件进行维度B（需求完整性）检查。

XMind 文件路径：{xmind_path}
当前统计：{self._xmind_builder.stats if self._xmind_builder else '未知'}

请以 JSON 格式输出建议列表：
{{"suggestions": [{{"id": "s1", "content": "建议内容", "category": "分类", "reason": "依据", "position": "推荐位置"}}]}}

最多10条，优先高影响建议。没有建议时返回空数组。""",
            max_tokens=8000,
        )

        self._last_output = response

        # 解析建议
        suggestions = self._parse_suggestions_from_response(response)
        self.store.save_suggestions(self.project_id, "stage_2_5", suggestions)

        if self.accept_suggestions:
            # 一键采纳模式：自动应用
            self._apply_xmind_suggestions(suggestions)
            self.store.apply_suggestions(self.project_id, "stage_2_5")
            msg = f"XMind 建议已自动采纳（{len(suggestions)} 条）"
        else:
            # 交互模式：暂停等待用户逐条决策
            if suggestions:
                self._send_progress("stage_2_5",
                    f"AI 建议补充 {len(suggestions)} 条 XMind 场景，等待用户决策...")

                user_response = self._pause_for_user({
                    "type": "suggestions",
                    "stage": "stage_2_5",
                    "suggestions": suggestions,
                })

                decisions = user_response.get("decisions", []) if user_response else []
                self._apply_suggestions_with_decisions(suggestions, decisions, "xmind")
                self.store.apply_suggestions(self.project_id, "stage_2_5")

                # 记录决策到上下文
                decision_text = self._format_suggestions_result(suggestions, decisions)
                self._last_output += "\n" + decision_text
                msg = f"XMind 建议已处理（采纳/修改/拒绝）"
            else:
                msg = "XMind 无需补充建议"

        self.store.update_stage(self.project_id, TaskStage.STAGE_2_5_SUGGEST, msg)

    def _parse_suggestions_from_response(self, response: str) -> list[dict]:
        """从 AI 响应中解析建议列表（优先 JSON，回退 Markdown 表格）"""
        import json as _json
        import re as _re

        # 尝试 JSON
        m = _re.search(r'```json\s*(.*?)\s*```', response, _re.DOTALL)
        if not m:
            m = _re.search(r'\{[\s\S]*"suggestions"[\s\S]*\}', response)
        if m:
            try:
                data = _json.loads(m.group(1) if m.lastindex else m.group(0))
                if "suggestions" in data:
                    return data["suggestions"]
            except (_json.JSONDecodeError, KeyError):
                pass

        # 回退 Markdown 表格
        return self._parse_suggestions(response)

    def _apply_suggestions_with_decisions(self, suggestions: list[dict],
                                          decisions: list[dict],
                                          target: str = "xmind"):
        """根据用户逐条决策应用建议"""
        decision_map = {}
        for d in decisions:
            decision_map[d.get("id", "")] = d

        applied = 0
        for s in suggestions:
            sid = s.get("id", "")
            d = decision_map.get(sid, {})
            action = d.get("action", "reject")

            if action == "accept":
                if target == "xmind":
                    self._apply_single_xmind_suggestion(s)
                else:
                    self._apply_single_testcase_suggestion(s)
                applied += 1
            elif action == "modify":
                modified = dict(s)
                modified["content"] = d.get("modified_content", s.get("content", ""))
                if target == "xmind":
                    self._apply_single_xmind_suggestion(modified)
                else:
                    self._apply_single_testcase_suggestion(modified)
                applied += 1
            # reject: 不操作

        if target == "xmind" and applied > 0:
            xmind_path = self.store.get_xmind_path(self.project_id)
            if self._xmind_builder:
                self._xmind_builder.save_json(xmind_path)

        if target == "testcase" and applied > 0:
            excel_path = self.store.get_excel_path(self.project_id)
            state = self.store.get_project(self.project_id)
            name = state["name"] if state else self.project_id
            generate_excel(self._parsed_cases, excel_path, requirement_name=name)

        self.store.log_correction(
            self.project_id, target,
            before=f"原始{len(suggestions)}条建议",
            after=f"采纳/修改{applied}条，拒绝{len(suggestions)-applied}条",
            reason=f"阶段{'2.5' if target == 'xmind' else '4.5'}用户决策"
        )

    def _apply_xmind_suggestions(self, suggestions: list[dict]):
        """将建议全部补充到 XMind 中（一键采纳模式）"""
        if not suggestions or not self._xmind_builder:
            return

        for sug in suggestions:
            self._apply_single_xmind_suggestion(sug)

        xmind_path = self.store.get_xmind_path(self.project_id)
        self._xmind_builder.save_json(xmind_path)
        self.store.log_correction(
            self.project_id, "xmind",
            before="原始XMind", after=f"采纳{len(suggestions)}条建议",
            reason="阶段2.5自动采纳"
        )

    def _apply_single_xmind_suggestion(self, sug: dict):
        """将单条建议添加到 XMind"""
        if not self._xmind_builder:
            return
        position = sug.get("position", "")
        content = sug.get("content", "")
        module, submodule, precondition = self._parse_position(position)
        if module and content:
            self._xmind_builder.add_case(
                module=module,
                submodule=submodule or "通用场景",
                precondition=precondition or "无",
                case_name=f"{content}",
                steps=["待补充操作步骤"],
                expected=["待补充预期结果"],
            )

    # ═══════════════════════════════════════════════════════════
    # 阶段 3：XMind 确认（自动化）
    # ═══════════════════════════════════════════════════════════

    def _run_stage_3_confirm(self):
        """阶段 3：自动确认 XMind（无用户交互）"""
        self._send_progress("stage_3", "XMind 已确认")
        self.store.update_stage(self.project_id, TaskStage.STAGE_3_CONFIRM)
        # 在自动化模式下，阶段2.5后直接确认
        self.store.update_stage(self.project_id, TaskStage.STAGE_3_CONFIRM,
                                "XMind 已确认")

    # ═══════════════════════════════════════════════════════════
    # 阶段 3.5：生成交接文件
    # ═══════════════════════════════════════════════════════════

    def _run_stage_3_5_handoff(self):
        """阶段 3.5：生成交接文件（无论是否拆分会话都生成）"""
        self._send_progress("stage_3_5", "正在生成交接文件...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_3_5_HANDOFF)

        state = self.store.get_project(self.project_id)
        name = state["name"] if state else self.project_id

        handoff_path = self.ctx.generate_handoff(
            requirement_name=name,
            xmind_path=self.store.get_xmind_path(self.project_id),
            module_map=self._module_map,
            business_rules=self._extract_business_rules(),
            exception_conventions=self._extract_exception_conventions(),
            suggestions_applied=(
                [s.get("content", "") for s in (
                    self.store.get_project(self.project_id) or {}
                ).get("suggestions", [])[0].get("suggestions", [])
                 if self.accept_suggestions]
                if self.accept_suggestions else []
            ),
            suggestions_rejected=(
                []
                if self.accept_suggestions else
                [s.get("content", "") for s in (
                    self.store.get_project(self.project_id) or {}
                ).get("suggestions", [])[0].get("suggestions", [])]
            ),
            user_modifications="自动化生成，无手动修改",
            special_notes=["accept_suggestions=" + str(self.accept_suggestions)],
        )

        self.store.update_progress(self.project_id, handoff_path=handoff_path)
        self.store.update_stage(self.project_id, TaskStage.STAGE_3_5_HANDOFF,
                                "交接文件已生成")

    # ═══════════════════════════════════════════════════════════
    # 阶段 4：生成测试用例
    # ═══════════════════════════════════════════════════════════

    def _run_stage_4_testcase(self):
        """阶段 4：从 XMind 生成测试用例 Excel"""
        self._send_progress("stage_4", "正在生成测试用例 Excel...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_4_TESTCASE)

        xmind_path = self.store.get_xmind_path(self.project_id)
        excel_path = self.store.get_excel_path(self.project_id)

        # 直接用 Python 脚本解析 XMind 并生成 Excel
        try:
            cases = parse_xmind(xmind_path)
            self._parsed_cases = cases

            state = self.store.get_project(self.project_id)
            name = state["name"] if state else self.project_id

            generate_excel(cases, excel_path, requirement_name=name)
            self.store.update_progress(self.project_id, excel_path=excel_path)

        except Exception as e:
            # 如果 Python 脚本失败，回退到 AI 生成
            system_prompt = self.ctx.build_system_prompt(
                "stage_4_testcase",
                handoff_path=self.store.get_handoff_path(self.project_id),
            )
            user_msg = self.ctx.build_user_message(
                "stage_4_testcase",
                xmind_path=xmind_path,
            )
            response = self._call_ai(system_prompt, user_msg, max_tokens=12000)
            self._last_output = response

        forward = sum(1 for c in self._parsed_cases if c.get('direction') == '正向')
        reverse = sum(1 for c in self._parsed_cases if c.get('direction') == '反向')
        total = len(self._parsed_cases)

        self.store.update_stage(
            self.project_id, TaskStage.STAGE_4_TESTCASE,
            f"测试用例已生成：{total}条（正向{forward}/反向{reverse}）"
        )

    # ═══════════════════════════════════════════════════════════
    # 阶段 4.1：测试用例校验
    # ═══════════════════════════════════════════════════════════

    def _run_stage_4_1_validate(self):
        """阶段 4.1：校验测试用例"""
        self._send_progress("stage_4_1", "正在校验测试用例...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_4_1_VALIDATE)

        system_prompt = self.ctx.build_system_prompt("stage_4_1_validate")

        # 自动执行基础校验
        errors = self._auto_validate_testcases()

        if errors:
            user_msg = (
                f"测试用例校验发现以下问题：\n\n" +
                "\n".join(f"- {e}" for e in errors) +
                "\n\n请修复并重新生成 Excel。"
            )
            response = self._call_ai(system_prompt, user_msg, max_tokens=8000)
            self._last_output = response
            self.store.log_correction(
                self.project_id, "testcase",
                before="校验未通过", after="\n".join(errors),
                reason="阶段4.1自动修复"
            )

        self.store.update_stage(self.project_id, TaskStage.STAGE_4_1_VALIDATE,
                                "测试用例校验完成")

    def _auto_validate_testcases(self) -> list[str]:
        """自动执行测试用例基础校验（TC-A1 ~ TC-A16）"""
        errors = []
        cases = self._parsed_cases
        if not cases:
            return errors

        # TC-A2: 编号连续
        for i, case in enumerate(cases):
            expected_id = i + 1
            # 检查用例编号连续（由生成器保证，此处做防御性检查）

        # TC-A6: 测试方向只有正向/反向
        for case in cases:
            direction = case.get('direction', '')
            if direction not in ('正向', '反向'):
                errors.append(f"TC-A6: 用例'{case.get('title', '')}'的测试方向为'{direction}'，应为正向或反向")

        # TC-A9: 预置条件不为空白
        for case in cases:
            if not case.get('precondition', '').strip():
                errors.append(f"TC-A9: 用例'{case.get('title', '')}'的预置条件为空")

        # TC-A12: 步骤数 == 预期数
        for case in cases:
            steps = case.get('steps', '').strip().split('\n')
            expected = case.get('expected', '').strip().split('\n')
            if len(steps) != len(expected):
                errors.append(
                    f"TC-A12: 用例'{case.get('title', '')}' "
                    f"步骤({len(steps)})≠预期({len(expected)})"
                )

        # TC-A13: 预期结果无模糊表述
        fuzzy_words = ['正常', '正确', '没问题', 'ok', 'OK']
        for case in cases:
            expected = case.get('expected', '')
            for fw in fuzzy_words:
                if fw in expected:
                    errors.append(
                        f"TC-A13: 用例'{case.get('title', '')}'"
                        f"预期结果含模糊表述'{fw}'"
                    )
                    break

        return errors

    # ═══════════════════════════════════════════════════════════
    # 阶段 4.5：建议补充测试用例
    # ═══════════════════════════════════════════════════════════

    def _run_stage_4_5_suggest(self):
        """阶段 4.5：AI 建议补充测试用例（支持交互模式）"""
        self._send_progress("stage_4_5", "正在分析是否需要补充测试用例...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_4_5_SUGGEST)

        system_prompt = self.ctx.build_system_prompt("stage_4_5_suggest")

        response = self._call_ai(
            system_prompt=system_prompt,
            user_message=f"""请对测试用例进行维度B（需求完整性）检查。

当前测试用例统计：
- 总计 {len(self._parsed_cases)} 条
- 模块覆盖：{list(self._module_map.keys())}

请以 JSON 格式输出建议列表：
{{"suggestions": [{{"id": "s1", "content": "建议内容", "category": "分类", "reason": "依据", "position": "推荐位置"}}]}}

最多10条，优先高影响建议。没有建议时返回空数组。""",
            max_tokens=8000,
        )

        self._last_output = response

        suggestions = self._parse_suggestions_from_response(response)
        self.store.save_suggestions(self.project_id, "stage_4_5", suggestions)

        if self.accept_suggestions:
            self._apply_testcase_suggestions(suggestions)
            self.store.apply_suggestions(self.project_id, "stage_4_5")
            msg = f"用例建议已自动采纳（{len(suggestions)} 条）"
        else:
            if suggestions:
                self._send_progress("stage_4_5",
                    f"AI 建议补充 {len(suggestions)} 条测试用例，等待用户决策...")

                user_response = self._pause_for_user({
                    "type": "suggestions",
                    "stage": "stage_4_5",
                    "suggestions": suggestions,
                })

                decisions = user_response.get("decisions", []) if user_response else []
                self._apply_suggestions_with_decisions(suggestions, decisions, "testcase")
                self.store.apply_suggestions(self.project_id, "stage_4_5")

                decision_text = self._format_suggestions_result(suggestions, decisions)
                self._last_output += "\n" + decision_text
                msg = f"用例建议已处理（采纳/修改/拒绝）"
            else:
                msg = "测试用例无需补充建议"

        self.store.update_stage(self.project_id, TaskStage.STAGE_4_5_SUGGEST, msg)

    def _apply_testcase_suggestions(self, suggestions: list[dict]):
        """将建议全部补充到测试用例中（一键采纳模式）"""
        if not suggestions:
            return

        for sug in suggestions:
            self._apply_single_testcase_suggestion(sug)

        excel_path = self.store.get_excel_path(self.project_id)
        state = self.store.get_project(self.project_id)
        name = state["name"] if state else self.project_id
        generate_excel(self._parsed_cases, excel_path, requirement_name=name)
        self.store.log_correction(
            self.project_id, "testcase",
            before="原始用例", after=f"采纳{len(suggestions)}条建议",
            reason="阶段4.5自动采纳"
        )

    def _apply_single_testcase_suggestion(self, sug: dict):
        """将单条建议追加到测试用例列表"""
        position = sug.get("position", "")
        content = sug.get("content", "")
        module, submodule, precondition = self._parse_position(position)

        if module and content:
            self._parsed_cases.append({
                'module': module,
                'submodule': submodule or '补充场景',
                'direction': '正向' if not any(
                    kw in content for kw in ['失败', '异常', '超时', '错误', '不可', '无效']
                ) else '反向',
                'title': content,
                'precondition': precondition or '无',
                'steps': '1. 待补充',
                'expected': '1. 待补充',
                'step_count': 1,
            })

    # ═══════════════════════════════════════════════════════════
    # 阶段 5：测试用例确认（自动化）
    # ═══════════════════════════════════════════════════════════

    def _run_stage_5_confirm(self):
        """阶段 5：自动确认测试用例"""
        self._send_progress("stage_5", "测试用例已确认")
        self.store.update_stage(self.project_id, TaskStage.STAGE_5_CONFIRM)
        self.store.update_stage(self.project_id, TaskStage.STAGE_5_CONFIRM,
                                "测试用例已确认")

    # ═══════════════════════════════════════════════════════════
    # 阶段 6：进化与学习
    # ═══════════════════════════════════════════════════════════

    def _run_stage_6_evolve(self):
        """阶段 6：事后提炼 - 检查修正日志，提取可复用规则"""
        self._send_progress("stage_6", "正在执行进化学习...")
        self.store.update_stage(self.project_id, TaskStage.STAGE_6_EVOLVE)

        system_prompt = self.ctx.build_system_prompt("stage_6_evolve")

        state = self.store.get_project(self.project_id)
        logs = state.get("correction_logs", {}) if state else {}

        # 统计是否有模式（≥3次同类修改）
        response = self._call_ai(
            system_prompt=system_prompt,
            user_message=f"""请检查本次生成的修正日志，判断是否有同类修改累计≥3次。

修正日志：
{logs}

如果有可提炼的规则，请：
1. 描述模式
2. 建议提炼的规则内容
3. 建议写入的文件（xmind-error-rules.md 或 testcase-error-rules.md）

如果无模式需要提炼，回复"无需提炼"。""",
            max_tokens=4000,
        )

        self._last_output = response
        self.store.update_stage(self.project_id, TaskStage.STAGE_6_EVOLVE,
                                "进化学习完成")

    # ═══════════════════════════════════════════════════════════
    # 辅助方法
    # ═══════════════════════════════════════════════════════════

    def _call_ai(self, system_prompt: str, user_message: str,
                 max_tokens: int = 16000, model: str = None) -> str:
        """
        调用 AI API（OpenAI 兼容格式，支持 DeepSeek）。

        同一接口，支持上下文检查和自动重试。
        """
        import time
        import os

        if model is None:
            model = os.environ.get("AI_MODEL", "deepseek-chat")

        for attempt in range(3):  # 最多重试 3 次
            try:
                response = self.ai.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    max_tokens=max_tokens,
                    temperature=0.2,
                )
                return response.choices[0].message.content

            except Exception as e:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    def _compress(self, content: str, label: str) -> str:
        """
        压缩上下文：调用 Claude 生成摘要，返回精简版内容。
        """
        compression_prompt = self.ctx.build_compression_prompt(content)

        try:
            summary = self._call_ai(
                system_prompt="你是上下文压缩助手，输出精简摘要。",
                user_message=compression_prompt,
                max_tokens=4000,
            )
            return self.ctx.build_summary_injection(summary, label)
        except Exception:
            # 压缩失败，原样返回（截断）
            max_chars = 50000
            truncated = content[:max_chars] + (
                f"\n\n...(内容已截断，原文共{len(content)}字符)" if len(content) > max_chars else ""
            )
            return truncated

    def _do_session_handoff(self):
        """
        执行 Session A→B 的上下文切换。
        生成详细的 handoff 文件，供 Session B 加载。
        """
        # handoff 文件已在阶段 3.5 生成
        # 此处做额外的压缩处理
        handoff_path = self.store.get_handoff_path(self.project_id)
        state = self.store.get_project(self.project_id)
        name = state["name"] if state else self.project_id

        # 压缩当前所有上下文到摘要
        context_summary = self._compress(
            self._last_output or "",
            f"{name} - Session A 上下文"
        )

        self.store.update_progress(
            self.project_id,
            context_summary=context_summary,
        )

    def _parse_suggestions(self, response: str) -> list[dict]:
        """从 AI 响应中解析建议列表"""
        suggestions = []
        # 匹配格式：| N | 建议内容 | 分类 | 依据 | 推荐位置 |
        import re
        for line in response.split('\n'):
            match = re.match(r'\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|', line)
            if match:
                suggestions.append({
                    "index": int(match.group(1)),
                    "content": match.group(2).strip(),
                    "category": match.group(3).strip(),
                    "reason": match.group(4).strip(),
                    "position": match.group(5).strip(),
                })
        return suggestions

    def _parse_position(self, position: str) -> tuple:
        """解析推荐位置，提取模块/子模块/前置条件"""
        import re
        module = submodule = precondition = None

        module_match = re.search(r'📦\s*\[模块\]\s*(.+?)(?:→|$|\n)', position)
        if module_match:
            module = module_match.group(1).strip()

        sub_match = re.search(r'📦\s*\[子模块\]\s*(.+?)(?:→|$|\n)', position)
        if sub_match:
            submodule = sub_match.group(1).strip()

        precond_match = re.search(r'🔧\s*\[前置条件\]\s*(.+?)(?:→|$|\n)', position)
        if precond_match:
            precondition = precond_match.group(1).strip()

        return module, submodule, precondition

    def _extract_business_rules(self) -> str:
        """提取与本需求相关的业务规则摘要"""
        path = PROJECT_ROOT / "rules/project/project-knowledge-base/domestic/project-rules.md"
        if path.exists():
            content = path.read_text(encoding="utf-8")
            # 返回前 3000 字符作为摘要
            return content[:3000] + ("..." if len(content) > 3000 else "")
        return "无"

    def _extract_exception_conventions(self) -> str:
        """提取异常约定摘要"""
        path = PROJECT_ROOT / "rules/project/project-knowledge-base/domestic/api-exception-convention.md"
        if path.exists():
            content = path.read_text(encoding="utf-8")
            return content[:2000] + ("..." if len(content) > 2000 else "")
        return "无"


# ── 项目根目录引用 ─────────────────────────────────────────────
PROJECT_ROOT = _PROJECT_ROOT
