"""
FastAPI 服务入口
================
提供 REST API：
- 项目管理：上传文档、一键生成、查询状态、下载文件
- 知识库管理：查看/编辑 rules/ 下的 Markdown 文件

启动：
    cd 项目根目录/
    uvicorn server.main:app --host 0.0.0.0 --port 8000

环境变量：
    AI_API_KEY          - AI API 密钥（必需，支持 DeepSeek 等兼容 OpenAI 的 API）
    AI_BASE_URL         - API 地址（默认 https://api.deepseek.com）
    AI_MODEL            - 模型名称（默认 deepseek-chat）
    ADMIN_TOKEN         - 知识库管理密码（默认 admin123）
"""

import os
import io
import uuid
import shutil
import asyncio
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

import asyncio
import sys
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, Query, Header, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from openai import OpenAI

from .models import (
    ProjectCreate, GenerateRequest, ProjectStatus, ProjectFiles,
    KnowledgeBaseFile, KnowledgeBaseUpdate, ErrorResponse, TaskStatus,
)
from .task_store import TaskStore
from .workflow_engine import WorkflowEngine
from .conversation_manager import ConversationManager

# ── 配置 ───────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.deepseek.com")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-chat")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "admin123")

# ── 初始化 ─────────────────────────────────────────────────────
app = FastAPI(
    title="测试用例生成框架 API",
    description="一键从需求文档生成 XMind 和测试用例 Excel",
    version="2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = TaskStore()

# AI 客户端（延迟初始化，支持 DeepSeek 及兼容 OpenAI 的服务）
_ai_client = None


def get_ai_client():
    global _ai_client
    if _ai_client is None:
        if not AI_API_KEY:
            raise HTTPException(500, "未配置 AI_API_KEY 环境变量")
        _ai_client = OpenAI(
            api_key=AI_API_KEY,
            base_url=AI_BASE_URL,
        )
    return _ai_client


# ═══════════════════════════════════════════════════════════════
# 项目管理 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/projects")
async def list_projects():
    """列出所有项目"""
    return store.list_projects()


@app.post("/api/projects", response_model=dict)
async def create_project(file: UploadFile = File(...)):
    """
    上传需求文档，创建项目。

    支持格式：.md / .txt（纯文本）、.docx（自动提取文本）
    返回 project_id，用于后续所有操作。
    """
    content = await file.read()
    filename = file.filename or "未命名需求.md"
    suffix = Path(filename).suffix.lower()

    # ── 根据文件类型提取文本 ──
    if suffix == '.docx':
        text = _extract_docx_text(content, filename)
    elif suffix in ('.md', '.txt'):
        text = content.decode("utf-8")
    else:
        # 尝试按 UTF-8 解码，失败则按 GBK
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = content.decode("gbk")
            except UnicodeDecodeError:
                raise HTTPException(400, f"不支持的文件编码: {filename}，请转换为 UTF-8 或使用 .md/.txt/.docx 格式")

    if not text or not text.strip():
        raise HTTPException(400, f"文件内容为空或无法提取文本: {filename}")

    # 生成项目名（去掉扩展名）
    name = Path(filename).stem or "未命名需求"

    # 创建项目
    project_id = store.create_project(name, filename)

    # 保存为 .md 文件（统一格式）
    req_path = PROJECT_ROOT / "product-requirement" / "requirements" / f"{project_id}.md"
    req_path.parent.mkdir(parents=True, exist_ok=True)
    req_path.write_text(text, encoding="utf-8")

    store.set_requirement_path(project_id, str(req_path))

    return {
        "project_id": project_id,
        "name": name,
        "message": f"需求文档已上传（{len(text)} 字符）",
    }


def _extract_docx_text(content: bytes, filename: str) -> str:
    """
    从 .docx 文件提取文本。
    .docx 本质是 ZIP 包，内含 word/document.xml。
    """
    import zipfile
    from xml.etree import ElementTree

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            if 'word/document.xml' not in zf.namelist():
                raise HTTPException(400, f"无法解析 .docx 文件: {filename}，文件可能已损坏")

            xml_content = zf.read('word/document.xml')
            root = ElementTree.fromstring(xml_content)

            # 提取所有文本节点
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            paragraphs = []
            for p in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                texts = []
                for t in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'):
                    if t.text:
                        texts.append(t.text)
                if texts:
                    paragraphs.append(''.join(texts))

            text = '\n'.join(paragraphs)
            if not text.strip():
                raise HTTPException(400, f".docx 文件中未找到文本内容: {filename}")
            return text

    except zipfile.BadZipFile:
        raise HTTPException(400, f"无法解析 .docx 文件: {filename}，请确认文件格式正确")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"解析 .docx 文件失败: {filename} — {str(e)}")


@app.post("/api/projects/{project_id}/generate")
async def generate(project_id: str,
                   request: GenerateRequest,
                   background_tasks: BackgroundTasks):
    """
    一键生成：执行全流程，从需求文档 → XMind → 测试用例 Excel。

    - accept_suggestions: true = 全部采纳 AI 建议，false = 全部不采纳
    """
    state = store.get_project(project_id)
    if not state:
        raise HTTPException(404, f"项目 {project_id} 不存在")

    # 更新建议采纳开关
    store.set_accept_suggestions(project_id, request.accept_suggestions)

    # 检查需求文档是否存在
    req_path = store.get_requirement_path(project_id)
    if not req_path or not Path(req_path).exists():
        raise HTTPException(400, "需求文档不存在，请先上传")

    # 后台执行生成任务
    background_tasks.add_task(
        _run_generation,
        project_id=project_id,
        accept_suggestions=request.accept_suggestions,
    )

    return {
        "project_id": project_id,
        "message": "生成任务已启动",
        "accept_suggestions": request.accept_suggestions,
    }


@app.get("/api/projects/{project_id}/status", response_model=ProjectStatus)
async def get_status(project_id: str):
    """查询项目状态（进度、阶段、建议等）"""
    status = store.get_project_status(project_id)
    if not status:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    return status


@app.get("/api/projects/{project_id}/files", response_model=ProjectFiles)
async def get_files(project_id: str):
    """获取项目输出文件信息"""
    state = store.get_project(project_id)
    if not state:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    return store.get_project_files(project_id)


@app.get("/api/projects/{project_id}/download/xmind")
async def download_xmind(project_id: str):
    """下载 XMind 文件"""
    files = store.get_project_files(project_id)
    if not files.xmind_exists:
        raise HTTPException(404, "XMind 文件尚未生成")

    path = Path(files.xmind_path)
    if not path.exists():
        raise HTTPException(404, f"XMind 文件已过期或被清理: {files.xmind_path}")

    state = store.get_project(project_id)
    name = state["name"] if state else "output"
    return FileResponse(
        path,
        filename=f"{name}.xmind",
        media_type="application/octet-stream",
    )


@app.get("/api/projects/{project_id}/download/excel")
async def download_excel(project_id: str):
    """下载 Excel 文件"""
    files = store.get_project_files(project_id)
    if not files.excel_exists:
        raise HTTPException(404, "Excel 文件尚未生成")

    path = Path(files.excel_path)
    if not path.exists():
        raise HTTPException(404, f"Excel 文件已过期或被清理: {files.excel_path}")

    state = store.get_project(project_id)
    name = state["name"] if state else "output"
    return FileResponse(
        path,
        filename=f"{name}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/projects/{project_id}/download/handoff")
async def download_handoff(project_id: str):
    """下载交接文件（用于会话恢复）"""
    handoff_path = store.get_handoff_path(project_id)
    if not handoff_path or not Path(handoff_path).exists():
        raise HTTPException(404, "交接文件不存在")

    return FileResponse(
        Path(handoff_path),
        filename="xmind_handoff.md",
        media_type="text/markdown",
    )


@app.post("/api/projects/{project_id}/resume")
async def resume(project_id: str, background_tasks: BackgroundTasks):
    """
    从交接文件恢复执行（Session B 启动）。
    用于上下文不足时的手动恢复。
    """
    state = store.get_project(project_id)
    if not state:
        raise HTTPException(404, f"项目 {project_id} 不存在")

    handoff_path = store.get_handoff_path(project_id)
    if not handoff_path or not Path(handoff_path).exists():
        raise HTTPException(400, "交接文件不存在，无法恢复")

    # 从阶段4继续
    accept = state.get("accept_suggestions", True)
    background_tasks.add_task(
        _run_generation_from_stage,
        project_id=project_id,
        start_stage="stage_4_testcase",
        accept_suggestions=accept,
    )

    return {
        "project_id": project_id,
        "message": "已从交接文件恢复，从阶段4继续执行",
    }


# ═══════════════════════════════════════════════════════════════
# 知识库管理 API（Admin）
# ═══════════════════════════════════════════════════════════════

def _verify_admin(authorization: Optional[str] = Header(None)) -> Optional[str]:
    """验证 Admin Token，验证通过返回 None，失败抛异常"""
    if authorization is None:
        raise HTTPException(401, detail="缺少 Authorization Header")
    expected = f"Bearer {ADMIN_TOKEN}"
    if authorization != expected:
        raise HTTPException(401, detail="Admin Token 无效")
    return authorization


@app.get("/api/admin/knowledge-base")
async def list_knowledge_base(
    directory: str = Query(default="", description="子目录路径"),
    authorization: Optional[str] = Header(None),
):
    """
    列出知识库文件（需要 Admin Token）。

    目录示例：
    - rules/global/          → ?directory=global
    - rules/project/         → ?directory=project
    - rules/project/project-knowledge-base/domestic/ → ?directory=project/project-knowledge-base/domestic
    """
    _verify_admin(authorization)

    base = PROJECT_ROOT / "rules"
    target = base / directory if directory else base

    if not target.exists():
        raise HTTPException(404, f"目录不存在: rules/{directory}")

    files = []
    for f in target.rglob("*.md"):
        rel = f.relative_to(PROJECT_ROOT).as_posix()
        stat = f.stat()
        files.append(KnowledgeBaseFile(
            path=rel,
            name=f.name,
            size_bytes=stat.st_size,
            updated_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
        ))

    return {"directory": f"rules/{directory}", "files": files}


@app.get("/api/admin/knowledge-base/{file_path:path}")
async def get_knowledge_base_file(
    file_path: str,
    authorization: Optional[str] = Header(None),
):
    """查看知识库文件内容（需要 Admin Token）"""
    _verify_admin(authorization)

    full_path = PROJECT_ROOT / "rules" / file_path

    # 安全检查：防止路径遍历
    if not full_path.resolve().is_relative_to((PROJECT_ROOT / "rules").resolve()):
        raise HTTPException(403, "不允许访问 rules/ 外的文件")

    if not full_path.exists():
        raise HTTPException(404, f"文件不存在: {file_path}")

    if not full_path.suffix == ".md":
        raise HTTPException(400, "仅支持 .md 文件")

    content = full_path.read_text(encoding="utf-8")
    return {
        "path": file_path,
        "content": content,
        "size_bytes": len(content),
    }


@app.put("/api/admin/knowledge-base/{file_path:path}")
async def update_knowledge_base_file(
    file_path: str,
    body: KnowledgeBaseUpdate,
    authorization: Optional[str] = Header(None),
):
    """
    更新知识库文件内容（需要 Admin Token）。

    更新后立即生效，下次生成请求自动使用新内容。无需重启服务。
    """
    _verify_admin(authorization)

    full_path = PROJECT_ROOT / "rules" / file_path

    if not full_path.resolve().is_relative_to((PROJECT_ROOT / "rules").resolve()):
        raise HTTPException(403, "不允许修改 rules/ 外的文件")

    if not full_path.suffix == ".md":
        raise HTTPException(400, "仅支持 .md 文件")

    old_content = ""
    if full_path.exists():
        old_content = full_path.read_text(encoding="utf-8")
        backup_path = full_path.with_suffix(".md.bak")
        backup_path.write_text(old_content, encoding="utf-8")

    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(body.content, encoding="utf-8")

    return {
        "path": file_path,
        "message": "知识库文件已更新（下次生成请求自动生效）",
        "old_size": len(old_content),
        "new_size": len(body.content),
    }


@app.post("/api/admin/knowledge-base/{file_path:path}")
async def create_knowledge_base_file(
    file_path: str,
    body: KnowledgeBaseUpdate,
    authorization: Optional[str] = Header(None),
):
    """创建新的知识库文件（需要 Admin Token）"""
    _verify_admin(authorization)

    full_path = PROJECT_ROOT / "rules" / file_path

    if not full_path.resolve().is_relative_to((PROJECT_ROOT / "rules").resolve()):
        raise HTTPException(403, "不允许在 rules/ 外创建文件")

    if full_path.exists():
        raise HTTPException(409, f"文件已存在: {file_path}，请使用 PUT 更新")

    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(body.content, encoding="utf-8")

    return {
        "path": file_path,
        "message": "知识库文件已创建",
    }


@app.delete("/api/admin/knowledge-base/{file_path:path}")
async def delete_knowledge_base_file(
    file_path: str,
    authorization: Optional[str] = Header(None),
):
    """删除知识库文件（需要 Admin Token）"""
    _verify_admin(authorization)

    full_path = PROJECT_ROOT / "rules" / file_path

    if not full_path.resolve().is_relative_to((PROJECT_ROOT / "rules").resolve()):
        raise HTTPException(403, "不允许删除 rules/ 外的文件")

    if not full_path.exists():
        raise HTTPException(404, f"文件不存在: {file_path}")

    backup_path = full_path.with_suffix(".md.bak")
    shutil.copy2(full_path, backup_path)
    full_path.unlink()

    return {
        "path": file_path,
        "message": "文件已删除（备份保留在 .md.bak）",
    }


# ═══════════════════════════════════════════════════════════════
# WebSocket 端点（实时对话 + 进度推送）
# ═══════════════════════════════════════════════════════════════

@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """
    WebSocket 连接端点。

    支持的消息类型（前端→后端）：
    - start: 启动生成 {type: "start", accept_suggestions: bool}
    - resume: 回复暂停 {type: "resume", response: {answers: [...]} | {decisions: [...]}}
    - cancel: 取消任务 {type: "cancel"}

    服务端推送的消息类型（后端→前端）：
    - progress: 进度更新 {type: "progress", stage, message, progress_pct}
    - pause: 暂停等待输入 {type: "pause", data: {...}}
    - complete: 生成完成 {type: "complete", files: {...}}
    - error: 错误 {type: "error", message}
    - heartbeat: 心跳 {type: "heartbeat"}
    """
    await websocket.accept()

    conv_mgr = ConversationManager()
    queue: asyncio.Queue = asyncio.Queue()
    conv_mgr.connect(project_id, queue)

    # 检查是否有暂停状态（重连场景）
    state = store.get_project(project_id)
    if state:
        conv_state = state.get("conversation_state")
        if conv_state:
            await websocket.send_json({
                "type": "pause",
                "data": conv_state.get("data", {}),
                "reconnect": True,
            })

    async def sender():
        """从 ConversationManager 队列读取消息，发送到前端"""
        try:
            while True:
                msg = await queue.get()
                try:
                    await websocket.send_json(msg)
                except Exception:
                    break  # 前端断开
        except asyncio.CancelledError:
            pass

    async def receiver():
        """从前端接收消息，处理 start/resume/cancel"""
        try:
            while True:
                data = await websocket.receive_json()
                msg_type = data.get("type", "")

                if msg_type == "start":
                    accept = data.get("accept_suggestions", True)
                    conv_mgr.set_event_loop(asyncio.get_running_loop())

                    # 使用 asyncio.create_task（WebSocket 生命周期内）
                    # 不能用 BackgroundTasks（那是 HTTP 专用的）
                    asyncio.create_task(
                        _run_generation_ws(project_id, accept)
                    )

                elif msg_type == "resume":
                    # 用户对暂停的回复
                    response = data.get("response", {})
                    conv_mgr.resume(project_id, response)

                elif msg_type == "cancel":
                    conv_mgr.cancel_pause(project_id)
                    await websocket.send_json({
                        "type": "error",
                        "message": "任务已取消",
                    })

        except (WebSocketDisconnect, asyncio.CancelledError):
            pass

    try:
        # 并发运行 sender 和 receiver
        await asyncio.gather(
            sender(),
            receiver(),
            conv_mgr.heartbeat_loop(project_id),
        )
    except Exception:
        pass
    finally:
        conv_mgr.disconnect(project_id)


# ═══════════════════════════════════════════════════════════════
# 系统 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health():
    """健康检查"""
    return {
        "status": "ok",
        "api_key_configured": bool(AI_API_KEY),
        "provider": "deepseek" if "deepseek" in AI_BASE_URL else "custom",
        "model": AI_MODEL,
    }


@app.post("/api/admin/cleanup")
async def cleanup_expired():
    """手动触发过期文件清理"""
    count = store.cleanup_expired_files()
    return {"cleaned": count, "message": f"已清理 {count} 个过期项目"}


# ═══════════════════════════════════════════════════════════════
# 后台任务
# ═══════════════════════════════════════════════════════════════

async def _run_generation(project_id: str, accept_suggestions: bool):
    """后台执行全流程生成（在线程池中运行，避免阻塞事件循环）"""
    import traceback

    conv_mgr = ConversationManager()

    def _sync_run():
        client = get_ai_client()
        engine = WorkflowEngine(project_id, client, accept_suggestions,
                                conv_mgr=conv_mgr)
        return engine.run()

    try:
        result = await asyncio.to_thread(_sync_run)
        return result
    except Exception as e:
        traceback.print_exc()
        store.update_status(project_id, TaskStatus.FAILED, str(e))
        conv_mgr.send(project_id, {
            "type": "error",
            "message": str(e),
        })


async def _run_generation_ws(project_id: str, accept_suggestions: bool):
    """
    WebSocket 触发的生成任务。
    """
    import traceback

    conv_mgr = ConversationManager()

    def _sync_run():
        client = get_ai_client()
        engine = WorkflowEngine(project_id, client, accept_suggestions,
                                conv_mgr=conv_mgr)
        return engine.run()

    try:
        result = await asyncio.to_thread(_sync_run)
        return result
    except Exception as e:
        msg = f"生成失败: {str(e)}"
        traceback.print_exc()
        # 安全更新状态（项目可能不存在）
        try:
            store.update_status(project_id, TaskStatus.FAILED, msg)
        except Exception:
            pass
        conv_mgr.send(project_id, {"type": "error", "message": msg})


async def _run_generation_from_stage(project_id: str,
                                      start_stage: str,
                                      accept_suggestions: bool):
    """从指定阶段恢复执行"""
    return await _run_generation(project_id, accept_suggestions)


# ═══════════════════════════════════════════════════════════════
# 前端静态文件（生产模式）
# 在所有 API 路由之后挂载，API 优先匹配
# ═══════════════════════════════════════════════════════════════

frontend_dist = PROJECT_ROOT / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


# ═══════════════════════════════════════════════════════════════
# 启动
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    import sys
    # 确保项目根目录在 path 中
    project_root = str(Path(__file__).resolve().parent.parent)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    uvicorn.run(
        "server.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
