"""
数据模型定义
============
定义所有 API 请求/响应模型、任务状态枚举、建议数据结构。
"""

import enum
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════
# 任务阶段枚举
# ═══════════════════════════════════════════════════════════════

class TaskStage(str, enum.Enum):
    """任务执行的阶段"""
    UPLOADED = "uploaded"               # 需求文档已上传
    STAGE_0_INIT = "stage_0_init"       # 初始化：加载规则
    STAGE_0_5_MODULE = "stage_0_5"      # 模块识别
    STAGE_1_INTERPRET = "stage_1"       # 需求解读
    STAGE_2_XMIND = "stage_2"           # 生成 XMind
    STAGE_2_1_VALIDATE = "stage_2_1"    # XMind 校验
    STAGE_2_5_SUGGEST = "stage_2_5"     # XMind 建议补充
    STAGE_3_CONFIRM = "stage_3"         # XMind 确认（自动）
    STAGE_3_5_HANDOFF = "stage_3_5"     # 生成交接文件
    STAGE_4_TESTCASE = "stage_4"        # 生成测试用例
    STAGE_4_1_VALIDATE = "stage_4_1"    # 测试用例校验
    STAGE_4_5_SUGGEST = "stage_4_5"     # 测试用例建议补充
    STAGE_5_CONFIRM = "stage_5"         # 测试用例确认（自动）
    STAGE_6_EVOLVE = "stage_6"          # 进化与学习机制
    COMPLETED = "completed"             # 全部完成
    FAILED = "failed"                   # 失败


class TaskStatus(str, enum.Enum):
    """任务运行状态"""
    PENDING = "pending"             # 等待执行
    RUNNING = "running"             # 执行中
    WAITING_USER = "waiting_user"   # 暂停等待用户输入（对话窗口模式）
    PAUSED = "paused"               # 需要上下文压缩后恢复（内部）
    COMPLETED = "completed"         # 已完成
    FAILED = "failed"               # 失败


# ═══════════════════════════════════════════════════════════════
# 建议相关
# ═══════════════════════════════════════════════════════════════

class SuggestionItem(BaseModel):
    """单条建议"""
    index: int = Field(description="建议序号，从1开始")
    content: str = Field(description="建议内容：要添加什么")
    category: str = Field(description="分类：约束规范性 / 需求完整性")
    reason: str = Field(description="依据：为什么建议添加")
    position: str = Field(description="推荐位置：放在产出物的哪里")


class SuggestionSet(BaseModel):
    """一个阶段的建议集合"""
    stage: str = Field(description="建议来源阶段：stage_2_5 或 stage_4_5")
    suggestions: list[SuggestionItem] = Field(default_factory=list)
    applied: bool = Field(default=False, description="是否已被采纳")


# ═══════════════════════════════════════════════════════════════
# 项目 / 任务模型
# ═══════════════════════════════════════════════════════════════

class ProjectBase(BaseModel):
    """项目基础信息"""
    name: str = Field(description="项目/需求名称")


class ProjectCreate(ProjectBase):
    """创建项目 - 上传需求文档"""
    pass


class GenerateRequest(BaseModel):
    """一键生成请求"""
    accept_suggestions: bool = Field(
        default=True,
        description="是否采纳 AI 建议：True=全部采纳，False=全部不采纳"
    )


class ProjectStatus(BaseModel):
    """项目状态响应"""
    project_id: str
    name: str
    stage: TaskStage
    status: TaskStatus
    progress_pct: int = Field(ge=0, le=100, description="进度百分比")
    message: str = Field(default="", description="当前状态描述")
    accept_suggestions: bool = Field(default=True)
    suggestions: list[SuggestionSet] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class ProjectFiles(BaseModel):
    """项目输出文件"""
    xmind_path: Optional[str] = None
    excel_path: Optional[str] = None
    xmind_exists: bool = False
    excel_exists: bool = False


class ErrorResponse(BaseModel):
    """错误响应"""
    error: str
    detail: str = ""


# ═══════════════════════════════════════════════════════════════
# 知识库管理
# ═══════════════════════════════════════════════════════════════

class KnowledgeBaseFile(BaseModel):
    """知识库文件信息"""
    path: str = Field(description="相对于 rules/ 的路径")
    name: str
    size_bytes: int
    updated_at: str


class KnowledgeBaseUpdate(BaseModel):
    """更新知识库文件请求"""
    content: str = Field(description="文件的新内容（Markdown）")


# ═══════════════════════════════════════════════════════════════
# 对话状态
# ═══════════════════════════════════════════════════════════════

class ConversationState(BaseModel):
    """暂停时的对话状态，持久化到 task_store"""
    paused_at_stage: str = Field(
        description="暂停所在的阶段：stage_1 / stage_2_5 / stage_4_5"
    )
    pause_type: str = Field(
        description="暂停类型：questions / suggestions"
    )
    data: dict = Field(
        default_factory=dict,
        description="前端渲染所需的完整数据（问题列表或建议列表）"
    )
    paused_at: str = Field(
        default="",
        description="暂停发生的时间 ISO 格式"
    )


# ═══════════════════════════════════════════════════════════════
# 阶段映射工具
# ═══════════════════════════════════════════════════════════════

STAGE_ORDER: dict[TaskStage, int] = {
    TaskStage.UPLOADED: 0,
    TaskStage.STAGE_0_INIT: 5,
    TaskStage.STAGE_0_5_MODULE: 10,
    TaskStage.STAGE_1_INTERPRET: 20,
    TaskStage.STAGE_2_XMIND: 30,
    TaskStage.STAGE_2_1_VALIDATE: 35,
    TaskStage.STAGE_2_5_SUGGEST: 40,
    TaskStage.STAGE_3_CONFIRM: 48,
    TaskStage.STAGE_3_5_HANDOFF: 50,
    TaskStage.STAGE_4_TESTCASE: 60,
    TaskStage.STAGE_4_1_VALIDATE: 65,
    TaskStage.STAGE_4_5_SUGGEST: 70,
    TaskStage.STAGE_5_CONFIRM: 80,
    TaskStage.STAGE_6_EVOLVE: 90,
    TaskStage.COMPLETED: 100,
    TaskStage.FAILED: -1,
}


def get_progress_pct(stage: TaskStage) -> int:
    """根据阶段返回百分比"""
    return STAGE_ORDER.get(stage, 0)


STAGE_MESSAGES: dict[TaskStage, str] = {
    TaskStage.UPLOADED: "需求文档已上传，等待生成",
    TaskStage.STAGE_0_INIT: "正在初始化规则引擎...",
    TaskStage.STAGE_0_5_MODULE: "正在识别 PRD 涉及的模块...",
    TaskStage.STAGE_1_INTERPRET: "正在解读需求文档...",
    TaskStage.STAGE_2_XMIND: "正在生成 XMind 思维导图...",
    TaskStage.STAGE_2_1_VALIDATE: "正在校验 XMind 结构...",
    TaskStage.STAGE_2_5_SUGGEST: "AI 正在建议补充 XMind...",
    TaskStage.STAGE_3_CONFIRM: "正在应用建议...",
    TaskStage.STAGE_3_5_HANDOFF: "正在生成交接文件...",
    TaskStage.STAGE_4_TESTCASE: "正在生成测试用例 Excel...",
    TaskStage.STAGE_4_1_VALIDATE: "正在校验测试用例...",
    TaskStage.STAGE_4_5_SUGGEST: "AI 正在建议补充测试用例...",
    TaskStage.STAGE_5_CONFIRM: "正在应用建议...",
    TaskStage.STAGE_6_EVOLVE: "正在执行进化学习...",
    TaskStage.COMPLETED: "生成完成",
    TaskStage.FAILED: "生成失败",
}
