"""
任务存储层
==========
使用 JSON 文件持久化任务状态。
每个任务一个 JSON 文件，存储在 output/{project_id}/task_state.json
"""

import json
import os
import time
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .models import (
    TaskStage, TaskStatus, ProjectStatus, ProjectFiles,
    SuggestionItem, SuggestionSet, get_progress_pct, STAGE_MESSAGES,
)

# ── 项目根目录 ──────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
UPLOAD_DIR = PROJECT_ROOT / "product-requirement" / "requirements"

# ── 文件保留时间 ───────────────────────────────────────────────
FILE_RETENTION_HOURS = 24


class TaskStore:
    """任务状态持久化管理器"""

    def __init__(self):
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # ── 项目 CRUD ──────────────────────────────────────────

    def create_project(self, name: str, original_filename: str = "") -> str:
        """
        创建新项目，返回 project_id。

        project_id 格式：{name}_{timestamp}
        """
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        project_id = f"{name}_{ts}"

        state = {
            "project_id": project_id,
            "name": name,
            "stage": TaskStage.UPLOADED.value,
            "status": TaskStatus.PENDING.value,
            "progress_pct": 0,
            "message": "需求文档已上传",
            "accept_suggestions": True,
            "original_filename": original_filename,
            "requirement_path": "",
            "xmind_path": "",
            "excel_path": "",
            "handoff_path": "",
            "suggestions": [],
            "context_summary": "",
            "correction_logs": {"xmind": [], "testcase": []},
            "conversation_state": None,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }

        self._save(project_id, state)
        return project_id

    def get_project(self, project_id: str) -> Optional[dict]:
        """获取项目状态"""
        path = self._state_path(project_id)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    def get_project_status(self, project_id: str) -> Optional[ProjectStatus]:
        """获取格式化的项目状态"""
        state = self.get_project(project_id)
        if not state:
            return None

        suggestions = []
        for s in state.get("suggestions", []):
            items = [SuggestionItem(**item) for item in s.get("suggestions", [])]
            suggestions.append(SuggestionSet(
                stage=s["stage"],
                suggestions=items,
                applied=s.get("applied", False),
            ))

        return ProjectStatus(
            project_id=project_id,
            name=state["name"],
            stage=TaskStage(state["stage"]),
            status=TaskStatus(state["status"]),
            progress_pct=state["progress_pct"],
            message=state["message"],
            accept_suggestions=state.get("accept_suggestions", True),
            suggestions=suggestions,
            created_at=state.get("created_at", ""),
            updated_at=state.get("updated_at", ""),
        )

    def get_project_files(self, project_id: str) -> ProjectFiles:
        """获取项目输出文件信息"""
        state = self.get_project(project_id)
        if not state:
            return ProjectFiles()

        xmind_path = state.get("xmind_path", "")
        excel_path = state.get("excel_path", "")

        return ProjectFiles(
            xmind_path=xmind_path,
            excel_path=excel_path,
            xmind_exists=bool(xmind_path) and Path(xmind_path).exists(),
            excel_exists=bool(excel_path) and Path(excel_path).exists(),
        )

    def list_projects(self) -> list[dict]:
        """列出所有项目"""
        projects = []
        if OUTPUT_DIR.exists():
            for d in OUTPUT_DIR.iterdir():
                if d.is_dir():
                    state_file = d / "task_state.json"
                    if state_file.exists():
                        try:
                            state = json.loads(state_file.read_text(encoding="utf-8"))
                            projects.append({
                                "project_id": state.get("project_id"),
                                "name": state.get("name"),
                                "stage": state.get("stage"),
                                "status": state.get("status"),
                                "created_at": state.get("created_at"),
                            })
                        except (json.JSONDecodeError, KeyError):
                            pass
        # 按创建时间倒序
        projects.sort(key=lambda p: p.get("created_at", ""), reverse=True)
        return projects

    # ── 状态更新 ──────────────────────────────────────────

    def update_stage(self, project_id: str, stage: TaskStage,
                     message: str = None):
        """更新当前阶段"""
        state = self._load(project_id)
        state["stage"] = stage.value
        state["progress_pct"] = get_progress_pct(stage)
        state["message"] = message or STAGE_MESSAGES.get(stage, "")
        state["updated_at"] = datetime.now().isoformat()
        self._save(project_id, state)

    def update_status(self, project_id: str, status: TaskStatus,
                      message: str = None):
        """更新运行状态"""
        state = self._load(project_id)
        state["status"] = status.value
        if message:
            state["message"] = message
        state["updated_at"] = datetime.now().isoformat()
        self._save(project_id, state)

    def update_progress(self, project_id: str, **kwargs):
        """批量更新字段"""
        state = self._load(project_id)
        state.update(kwargs)
        state["updated_at"] = datetime.now().isoformat()
        self._save(project_id, state)

    def set_accept_suggestions(self, project_id: str, accept: bool):
        """设置是否采纳建议"""
        self.update_progress(project_id, accept_suggestions=accept)

    def save_suggestions(self, project_id: str, stage: str,
                         suggestions: list[dict]):
        """保存一个阶段的建议列表"""
        state = self._load(project_id)
        existing = state.get("suggestions", [])

        # 移除同阶段旧建议
        existing = [s for s in existing if s["stage"] != stage]

        existing.append({
            "stage": stage,
            "suggestions": suggestions,
            "applied": state.get("accept_suggestions", True),  # 根据全局开关
        })
        state["suggestions"] = existing
        state["updated_at"] = datetime.now().isoformat()
        self._save(project_id, state)

    def apply_suggestions(self, project_id: str, stage: str):
        """标记某个阶段的建议已采纳"""
        state = self._load(project_id)
        for s in state.get("suggestions", []):
            if s["stage"] == stage:
                s["applied"] = True
        state["updated_at"] = datetime.now().isoformat()
        self._save(project_id, state)

    # ── 文件路径管理 ──────────────────────────────────────

    def get_requirement_path(self, project_id: str) -> str:
        """获取需求文档路径"""
        state = self.get_project(project_id)
        if state and state.get("requirement_path"):
            return state["requirement_path"]
        # 默认路径
        return str(UPLOAD_DIR / f"{project_id}.md")

    def set_requirement_path(self, project_id: str, path: str):
        """设置需求文档路径"""
        self.update_progress(project_id, requirement_path=path)

    def get_xmind_path(self, project_id: str) -> str:
        """获取 XMind 输出路径"""
        state = self.get_project(project_id)
        name = state["name"] if state else project_id
        return str(OUTPUT_DIR / name / "xminds" / f"{name}.xmind")

    def get_excel_path(self, project_id: str) -> str:
        """获取 Excel 输出路径"""
        state = self.get_project(project_id)
        name = state["name"] if state else project_id
        return str(OUTPUT_DIR / name / "testcases" / f"{name}.xlsx")

    def get_handoff_path(self, project_id: str) -> str:
        """获取交接文件路径"""
        state = self.get_project(project_id)
        name = state["name"] if state else project_id
        return str(OUTPUT_DIR / name / "xmind_handoff.md")

    # ── 清理 ──────────────────────────────────────────────

    def cleanup_requirement_doc(self, project_id: str):
        """阶段6完成后清理需求文档"""
        state = self.get_project(project_id)
        if state and state.get("requirement_path"):
            req_path = Path(state["requirement_path"])
            if req_path.exists():
                req_path.unlink()
                # 如果目录为空也删除
                if req_path.parent != PROJECT_ROOT:
                    try:
                        req_path.parent.rmdir()
                    except OSError:
                        pass  # 目录非空，忽略

    def cleanup_expired_files(self):
        """清理超过保留时间的输出文件"""
        cutoff = datetime.now() - timedelta(hours=FILE_RETENTION_HOURS)
        if not OUTPUT_DIR.exists():
            return

        cleaned = 0
        for d in OUTPUT_DIR.iterdir():
            if d.is_dir():
                state_file = d / "task_state.json"
                if state_file.exists():
                    try:
                        state = json.loads(state_file.read_text(encoding="utf-8"))
                        updated = state.get("updated_at", "")
                        if updated:
                            updated_dt = datetime.fromisoformat(updated)
                            if updated_dt < cutoff:
                                shutil.rmtree(d)
                                cleaned += 1
                    except (json.JSONDecodeError, ValueError, OSError):
                        # 检查文件夹本身的修改时间
                        mtime = datetime.fromtimestamp(d.stat().st_mtime)
                        if mtime < cutoff:
                            try:
                                shutil.rmtree(d)
                                cleaned += 1
                            except OSError:
                                pass

        return cleaned

    # ── 内部方法 ──────────────────────────────────────────

    def _state_path(self, project_id: str) -> Path:
        """获取状态文件路径"""
        state = self._find_state_file(project_id)
        if state:
            return state
        # 新项目，根据命名推断路径
        name = project_id.rsplit("_", 2)[0] if "_" in project_id else project_id
        return OUTPUT_DIR / name / "task_state.json"

    def _find_state_file(self, project_id: str) -> Optional[Path]:
        """在 output/ 下查找已有状态文件"""
        if not OUTPUT_DIR.exists():
            return None
        for d in OUTPUT_DIR.iterdir():
            if d.is_dir():
                state_file = d / "task_state.json"
                if state_file.exists():
                    try:
                        state = json.loads(state_file.read_text(encoding="utf-8"))
                        if state.get("project_id") == project_id:
                            return state_file
                    except (json.JSONDecodeError, KeyError):
                        pass
        return None

    def _load(self, project_id: str) -> dict:
        """加载状态，不存在则抛出异常"""
        path = self._state_path(project_id)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        raise FileNotFoundError(f"项目 {project_id} 状态文件不存在")

    def _save(self, project_id: str, state: dict):
        """保存状态文件"""
        # 从 project_id 提取需求名称作为目录名
        name = state.get("name", project_id.rsplit("_", 2)[0] if "_" in project_id else project_id)
        project_dir = OUTPUT_DIR / name
        project_dir.mkdir(parents=True, exist_ok=True)

        state_path = project_dir / "task_state.json"
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    # ── 修正日志 ──────────────────────────────────────────

    def log_correction(self, project_id: str, target: str,
                       before: str, after: str, reason: str):
        """记录用户/自动修正到日志"""
        state = self._load(project_id)
        key = f"{target}_correction_log"  # xmind_correction_log 或 testcase_correction_log
        logs = state.get("correction_logs", {})
        if key not in logs:
            logs[key] = []
        logs[key].append({
            "timestamp": datetime.now().isoformat(),
            "before": before,
            "after": after,
            "reason": reason,
        })
        state["correction_logs"] = logs
        self._save(project_id, state)

    # ── 对话状态管理 ──────────────────────────────────────

    def set_conversation_state(self, project_id: str, state: dict):
        """保存对话暂停状态（用于 WebSocket 重连恢复）"""
        self.update_progress(project_id, conversation_state=state)

    def get_conversation_state(self, project_id: str) -> Optional[dict]:
        """获取当前对话暂停状态"""
        state = self.get_project(project_id)
        if state:
            return state.get("conversation_state")
        return None

    def clear_conversation_state(self, project_id: str):
        """清除对话状态（工作流继续后调用）"""
        self.update_progress(project_id, conversation_state=None)

    # ── 修正日志 ──────────────────────────────────────────

    def get_correction_count(self, project_id: str, pattern: str) -> int:
        """统计某种模式的修正次数（用于判断是否触发阶段6提炼）"""
        state = self._load(project_id)
        logs = state.get("correction_logs", {})
        count = 0
        for key in ["xmind_correction_log", "testcase_correction_log"]:
            for entry in logs.get(key, []):
                if pattern in entry.get("reason", ""):
                    count += 1
        return count
