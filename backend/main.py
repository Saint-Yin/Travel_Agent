"""
FastAPI 后端服务
提供 WebSocket 接口用于实时 Agent 执行
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langchain_core.runnables import RunnableConfig

from config import get_settings, settings
from schemas import ConversationMessage
from agent_manager import AgentManager
from logger import get_logger

# 初始化日志
logger = get_logger(__name__)


def format_messages_for_log(messages) -> list[str]:
    """格式化消息列表为易读的日志格式

    Args:
        messages: LangChain 消息列表

    Returns:
        格式化后的字符串列表
    """
    formatted = []

    for msg in messages:
        msg_type = type(msg).__name__
        content = getattr(msg, "content", "")

        # 映射消息类型到简短前缀
        type_prefix_map = {
            "SystemMessage": "sys",
            "HumanMessage": "user",
            "AIMessage": "assistant",
            "ToolMessage": "tool",
        }

        prefix = type_prefix_map.get(msg_type, msg_type.lower().replace("message", ""))

        # 处理特殊字符
        if isinstance(content, str):
            # 替换转义字符
            content = content.replace("\\n", "\n")
            content = content.replace("\\t", "\t")
            content = content.replace("\\r", "\r")
            content = content.replace('\\"', '"')
            content = content.replace("\\\\", "\\")
        elif isinstance(content, list):
            # 处理列表形式的 content（如 ToolMessage）
            content_parts = []
            for item in content:
                if isinstance(item, dict):
                    content_parts.append(str(item.get("text", item)))
                else:
                    content_parts.append(str(item))
            content = "\n".join(content_parts)

        # 截断过长的内容
        if len(content) > 1000:
            content = content[:1000] + "..."

        formatted.append(f"{prefix}: {content}")

    return formatted


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化
    logger.info("应用启动，开始初始化 Agent...")
    agent_manager = AgentManager.get_instance()
    success = await agent_manager.initialize()
    if success:
        logger.info("Agent 初始化成功，服务就绪")
    else:
        logger.error("Agent 初始化失败，服务可能不可用")

    yield

    # 关闭时清理
    logger.info("应用关闭，清理资源...")


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用"""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    # 配置 CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=settings.CORS_ALLOW_METHODS,
        allow_headers=settings.CORS_ALLOW_HEADERS,
    )

    # 注册路由
    register_routes(app)

    return app


def register_routes(app: FastAPI) -> None:
    """注册应用路由"""
    app.get("/")(root)
    app.get("/api/health")(health_check)
    app.websocket("/ws")(websocket_endpoint)


async def root() -> dict:
    """健康检查 - 根路径"""
    logger.info("健康检查请求")
    return {"status": "ok", "message": f"{settings.APP_NAME} is running"}


async def health_check() -> dict:
    """健康检查 - API 路径"""
    agent_manager = AgentManager.get_instance()
    if agent_manager.is_ready():
        return {
            "status": "healthy",
            "agent_ready": True,
            "message": "服务运行正常",
        }
    else:
        return {
            "status": "initializing",
            "agent_ready": False,
            "message": "Agent 正在初始化中",
        }


async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket 聊天接口"""
    await websocket.accept()
    logger.info(f"WebSocket 连接建立：{websocket.client}")

    # 初始化对话历史
    conversation_history: list[ConversationMessage] = []
    agent_manager = AgentManager.get_instance()

    try:
        while True:
            await handle_client_message(
                websocket=websocket,
                conversation_history=conversation_history,
                agent_manager=agent_manager,
            )

    except WebSocketDisconnect:
        logger.info("客户端断开连接")
    except Exception as e:
        logger.error(f"WebSocket 错误：{e}", exc_info=True)
        await safe_send_error(websocket, e)


async def handle_client_message(
    websocket: WebSocket,
    conversation_history: list[ConversationMessage],
    agent_manager: AgentManager,
) -> None:
    """处理客户端消息"""
    # 接收用户消息
    user_input = await websocket.receive_text()
    logger.info(f"收到用户消息：{user_input[:50]}...")

    # 发送确认
    await websocket.send_json(
        {
            "type": "received",
            "message": "开始处理...",
        }
    )

    # 获取 Agent
    agent = await agent_manager.get_agent()

    # 构建输入消息
    input_messages = build_input_messages(
        user_input=user_input,
        conversation_history=conversation_history,
    )

    # 执行并流式传输
    await execute_and_stream(
        websocket=websocket,
        agent=agent,
        input_messages=input_messages,
        conversation_history=conversation_history,
        user_input=user_input,
    )


def build_input_messages(
    user_input: str,
    conversation_history: list[ConversationMessage],
) -> list[dict]:
    """构建输入消息列表（支持渐进式技能加载）"""
    from skill_loader import get_skill_loader

    skill_loader = get_skill_loader()

    # 检测用户输入需要的技能
    detected_skills = skill_loader.detect_skills_from_input(user_input)

    # 生成渐进式 system prompt
    if detected_skills:
        logger.info(f"检测到需要的技能：{detected_skills}")
        system_prompt = skill_loader.generate_progressive_prompt(
            user_input=user_input, loaded_skills=[]
        )
    else:
        system_prompt = skill_loader.generate_system_prompt()

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend([msg.model_dump() for msg in conversation_history])
    messages.append({"role": "user", "content": user_input})

    return messages


async def execute_and_stream(
    websocket: WebSocket,
    agent,
    input_messages: list[dict],
    conversation_history: list[ConversationMessage],
    user_input: str,
) -> None:
    """执行 Agent 并流式传输结果"""
    logger.info(f"开始流式执行 Agent... (历史消息数：{len(conversation_history)})")

    try:
        # 创建事件回调
        async def send_event(event):
            """发送事件到 WebSocket"""
            try:
                logger.info(f"发送事件：{event.get('type')}")
                await websocket.send_json(event)
            except Exception as e:
                logger.error(f"发送事件失败：{e}")

        # 为当前请求设置事件回调
        if hasattr(agent, "middleware"):
            logger.info(f"Agent middleware 数量：{len(agent.middleware)}")
            for mw in agent.middleware:
                if hasattr(mw, "_event_callback"):
                    logger.info(f"设置事件回调：{type(mw).__name__}")
                    mw._event_callback = send_event
                    # 重置计数器
                    if hasattr(mw, "_llm_call_count"):
                        mw._llm_call_count = 0
                    if hasattr(mw, "_tool_call_count"):
                        mw._tool_call_count = 0
                else:
                    logger.warning(
                        f"Middleware 没有 _event_callback 属性：{type(mw).__name__}"
                    )
        else:
            logger.warning("Agent 没有 middleware 属性")

        config: RunnableConfig = {"recursion_limit": settings.RECURSION_LIMIT}

        result = await agent.graph.ainvoke({"messages": input_messages}, config=config)

        messages_result = result.get("messages", [])
        logger.debug(f"Agent 执行结果消息数：{len(messages_result)}")

        # 格式化消息日志
        formatted_messages = format_messages_for_log(messages_result)
        logger.info("📋 完整对话历史:")
        for msg in formatted_messages:
            logger.info(msg)

        final_content = messages_result[-1].content if messages_result else None

        logger.info(f"Agent 执行完成")

        # 发送 complete 事件
        if hasattr(agent, "middleware") and agent.middleware:
            summary = (
                agent.middleware[0].get_summary()
                if hasattr(agent.middleware[0], "get_summary")
                else {}
            )
            await websocket.send_json(
                {
                    "type": "complete",
                    "timestamp": datetime.now().isoformat(),
                    "llm_calls": summary.get("llm_calls", 0),
                    "tool_calls": summary.get("tool_calls", 0),
                    "total_tokens": summary.get("total_tokens", 0),
                    "input_tokens": summary.get("input_tokens", 0),
                    "output_tokens": summary.get("output_tokens", 0),
                    "duration": summary.get("duration", 0),
                }
            )

        if final_content:
            await websocket.send_json(
                {
                    "type": "final",
                    "content": final_content,
                }
            )
            logger.info(f"发送最终结果，长度：{len(final_content)}")

            update_conversation_history(
                conversation_history=conversation_history,
                user_input=user_input,
                ai_response=final_content,
            )
        else:
            await websocket.send_json(
                {
                    "type": "error",
                    "message": "未获取到响应",
                }
            )
            logger.warning("未获取到 Agent 响应")

    except asyncio.CancelledError:
        logger.warning("Agent 执行被取消（客户端断开连接）")
        raise
    except Exception as e:
        logger.error(f"Agent 执行出错：{e}", exc_info=True)
        await websocket.send_json({"type": "error", "message": str(e)})


def update_conversation_history(
    conversation_history: list[ConversationMessage],
    user_input: str,
    ai_response: str,
) -> None:
    """更新对话历史"""
    conversation_history.append(ConversationMessage(role="user", content=user_input))
    conversation_history.append(
        ConversationMessage(role="assistant", content=ai_response)
    )

    # 限制历史长度
    max_history = settings.MAX_CONVERSATION_HISTORY
    if len(conversation_history) > max_history:
        conversation_history = conversation_history[-max_history:]

    logger.info(f"当前对话历史：{len(conversation_history)} 条消息")


async def safe_send_error(websocket: WebSocket, error: Exception) -> None:
    """安全地发送错误消息"""
    try:
        await websocket.send_json({"type": "error", "message": str(error)})
    except Exception:
        pass


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
