"""
会话管理器
==========
管理 WebSocket 连接和工作流线程之间的消息传递和暂停/恢复。

设计要点：
- 工作流在后台线程中运行（asyncio.to_thread），WebSocket 在事件循环中运行
- 本模块作为两个世界之间的桥梁
- 单例模式：确保整个服务只有一个实例，所有线程共享

线程安全：
- _pause_events 和 _user_responses 受 _lock 保护
- send() 通过 asyncio.run_coroutine_threadsafe 安全地调度到事件循环
"""

import asyncio
import threading
import time
from typing import Optional

# 暂停超时：30分钟（用户离开后自动释放线程）
PAUSE_TIMEOUT = 30 * 60

# 心跳间隔：15秒（告诉前端 WS 还活着）
HEARTBEAT_INTERVAL = 15


class ConversationManager:
    """
    单例，管理所有项目的 WebSocket 连接和暂停/恢复状态。

    用法：
        # 在工作流线程中
        mgr = ConversationManager()
        mgr.send(project_id, {"type": "progress", "message": "..."})
        user_response = mgr.pause(project_id, {"type": "questions", ...})

        # 在 WebSocket 事件循环中
        mgr = ConversationManager()
        mgr.connect(project_id, queue)
        mgr.resume(project_id, {"answers": [...]})
    """

    _instance: Optional["ConversationManager"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    obj = super().__new__(cls)
                    obj._initialized = False
                    cls._instance = obj
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        # project_id → threading.Event（工作流暂停时等待的锁）
        self._pause_events: dict[str, threading.Event] = {}

        # project_id → dict（用户通过 WebSocket 回复的数据）
        self._user_responses: dict[str, dict] = {}

        # project_id → asyncio.Queue（服务端要推给前端 WS 的消息队列）
        self._message_queues: dict[str, asyncio.Queue] = {}

        # 主事件循环引用（由 main.py 在线程启动时设置）
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        # 保护 _pause_events / _user_responses 的锁
        self._data_lock = threading.Lock()

    # ═══════════════════════════════════════════════════════════
    # 事件循环
    # ═══════════════════════════════════════════════════════════

    def set_event_loop(self, loop: asyncio.AbstractEventLoop):
        """设置主事件循环引用（在 asyncio.to_thread 的线程中调用）"""
        self._loop = loop

    @property
    def loop(self) -> Optional[asyncio.AbstractEventLoop]:
        return self._loop

    # ═══════════════════════════════════════════════════════════
    # WebSocket 连接管理（在事件循环中调用）
    # ═══════════════════════════════════════════════════════════

    def connect(self, project_id: str, queue: asyncio.Queue):
        """WebSocket 连接时注册消息队列"""
        self._message_queues[project_id] = queue

    def disconnect(self, project_id: str):
        """WebSocket 断开时清理消息队列（不清理暂停状态，允许重连后继续）"""
        self._message_queues.pop(project_id, None)

    def is_connected(self, project_id: str) -> bool:
        """检查是否有活跃的 WebSocket 连接"""
        return project_id in self._message_queues

    # ═══════════════════════════════════════════════════════════
    # 消息发送（从工作流线程调用，线程安全）
    # ═══════════════════════════════════════════════════════════

    def send(self, project_id: str, message: dict):
        """
        从工作流线程发送消息到前端 WebSocket。

        线程安全：通过 asyncio.run_coroutine_threadsafe 调度到事件循环。
        如果没有活跃的 WebSocket 连接，消息会被丢弃（不报错）。
        """
        queue = self._message_queues.get(project_id)
        loop = self._loop
        if queue is None or loop is None:
            return  # 无连接或事件循环未设置，静默丢弃

        try:
            asyncio.run_coroutine_threadsafe(
                queue.put(message),
                loop,
            )
        except Exception:
            pass  # WS 可能已断开，忽略错误

    # ═══════════════════════════════════════════════════════════
    # 暂停 / 恢复机制
    # ═══════════════════════════════════════════════════════════

    def pause(self, project_id: str, data: dict,
              timeout: float = PAUSE_TIMEOUT) -> Optional[dict]:
        """
        暂停工作流，等待用户响应。

        **从工作流线程调用。会阻塞当前线程**，直到用户通过 WebSocket 回复或超时。

        参数：
            project_id: 项目ID
            data: 要发送给前端的暂停数据（questions 或 suggestions）
            timeout: 超时秒数，默认30分钟

        返回：
            用户响应 dict，超时返回 None
        """
        event = threading.Event()

        with self._data_lock:
            self._pause_events[project_id] = event
            self._user_responses.pop(project_id, None)  # 清除旧响应

        # 发送暂停消息到前端
        self.send(project_id, {
            "type": "pause",
            "data": data,
        })

        # 阻塞等待用户回复
        responded = event.wait(timeout=timeout)

        with self._data_lock:
            self._pause_events.pop(project_id, None)
            if responded:
                return self._user_responses.pop(project_id, None)
            else:
                self._user_responses.pop(project_id, None)
                return None  # 超时

    def resume(self, project_id: str, response: dict):
        """
        恢复暂停的工作流。

        **从 WebSocket 处理协程（事件循环）调用。**
        会唤醒在 pause() 中阻塞的工作流线程。
        """
        with self._data_lock:
            self._user_responses[project_id] = response
            event = self._pause_events.get(project_id)

        if event:
            event.set()

    def is_paused(self, project_id: str) -> bool:
        """检查项目是否处于暂停等待状态"""
        with self._data_lock:
            event = self._pause_events.get(project_id)
            if event is None:
                return False
            return not event.is_set()

    def cancel_pause(self, project_id: str):
        """
        取消暂停（用户主动取消任务，或前端关闭时调用）。

        会让 pause() 返回 None，工作流引擎据此判断任务被取消。
        """
        with self._data_lock:
            self._user_responses[project_id] = {"cancelled": True}
            event = self._pause_events.pop(project_id, None)

        if event:
            event.set()

    # ═══════════════════════════════════════════════════════════
    # 心跳
    # ═══════════════════════════════════════════════════════════

    async def heartbeat_loop(self, project_id: str):
        """
        心跳循环：定期 ping 前端确认连接存活。

        在前端 WebSocket 处理协程中作为后台任务运行。
        """
        while self.is_connected(project_id):
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            if not self.is_connected(project_id):
                break
            # 心跳消息（低开销，仅告知前端连接正常）
            queue = self._message_queues.get(project_id)
            if queue:
                try:
                    await queue.put({"type": "heartbeat"})
                except Exception:
                    break
