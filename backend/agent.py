"""
通用 Agent - 基于 LangGraph 的异步 Agent 实现
使用 langchain.agents 的中间件系统实现监控
支持对话导出、总结、渐进式技能加载
"""

import asyncio
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict, Annotated, Callable

from langchain.agents import create_agent as langchain_create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    AIMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from logger import get_logger
from config import settings

logger = get_logger("agent")
EXPORTS_DIR = Path(__file__).parent.parent / "exports"
EXPORTS_DIR.mkdir(exist_ok=True)


class AgentState(TypedDict):
    """Agent 状态"""

    messages: Annotated[List[BaseMessage], add_messages]
    export_requested: bool
    export_path: Optional[str]
    loaded_skills: List[str]
    skill_details_loaded: bool


class MonitoringMiddleware(AgentMiddleware):
    """监控中间件 - 异步方式，支持 LLM 和工具调用监控"""

    def __init__(self, logger=None, event_callback=None):
        super().__init__()
        self._logger = logger or get_logger("agent_middleware")
        self._event_callback = event_callback
        self._stats = {
            "llm_calls": 0,
            "tool_calls": 0,
            "total_tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "start_time": None,
        }
        self._llm_call_count = 0
        self._tool_call_count = 0
        self._start_time = None

    async def _emit_event(self, event):
        """异步发送事件到回调"""
        if self._event_callback:
            try:
                if asyncio.iscoroutinefunction(self._event_callback):
                    await self._event_callback(event)
                else:
                    self._event_callback(event)
            except Exception as e:
                self._logger.error(f"发送事件失败：{e}")

    async def abefore_agent(self, state, runtime):
        """Agent 执行前（异步）"""
        self._start_time = time.time()
        self._stats["start_time"] = self._start_time
        self._logger.info("=" * 60)
        self._logger.info("🚀 Agent 执行开始")
        self._logger.info("=" * 60)
        await self._emit_event(
            {"type": "start", "timestamp": datetime.now().isoformat()}
        )
        return None

    async def abefore_model(self, state, runtime):
        """LLM 调用前（异步）"""
        self._llm_call_count += 1
        self._stats["llm_calls"] += 1

        # 记录 LLM 调用详情
        messages = state.get("messages", []) if isinstance(state, dict) else []
        last_msg = messages[-1] if messages else None
        msg_preview = getattr(last_msg, "content", "")[:200] if last_msg else ""

        self._logger.info("-" * 60)
        self._logger.info(f"🤖 [LLM #{self._llm_call_count}] 开始调用")
        self._logger.info(
            f"   时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}"
        )
        self._logger.info(f"   消息数：{len(messages)}")
        self._logger.info(f"   最后消息预览：{msg_preview[:100]}...")
        self._logger.info("-" * 60)

        await self._emit_event(
            {
                "type": "llm_start",
                "timestamp": datetime.now().isoformat(),
                "call_number": self._llm_call_count,
            }
        )
        return None

    async def aafter_model(self, state, runtime):
        """LLM 调用后（异步）"""
        call_num = self._llm_call_count
        messages = state.get("messages", []) if isinstance(state, dict) else []

        if messages:
            last_msg = messages[-1]
            # 直接从 message 中提取 usage_metadata
            usage_metadata = getattr(last_msg, "usage_metadata", {})

            input_tokens = usage_metadata.get("input_tokens", 0)
            output_tokens = usage_metadata.get("output_tokens", 0)
            total_tokens = usage_metadata.get("total_tokens", 0)

            if usage_metadata:
                self._stats["input_tokens"] += input_tokens
                self._stats["output_tokens"] += output_tokens
                self._stats["total_tokens"] += total_tokens

            # 记录 LLM 响应详情
            content = getattr(last_msg, "content", "")[:200]
            self._logger.info("-" * 60)
            self._logger.info(f"✅ [LLM #{call_num}] 调用完成")
            self._logger.info(
                f"   时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}"
            )
            if usage_metadata:
                self._logger.info(
                    f"   Token 使用：输入={input_tokens}, 输出={output_tokens}, 总计={total_tokens}"
                )
                self._logger.info(
                    f"   累计 Token: 输入={self._stats['input_tokens']}, 输出={self._stats['output_tokens']}, 总计={self._stats['total_tokens']}"
                )
            self._logger.info(f"   响应预览：{content[:100]}...")
            self._logger.info("-" * 60)

            await self._emit_event(
                {
                    "type": "llm_end",
                    "timestamp": datetime.now().isoformat(),
                    "call_number": call_num,
                    "tokens": {
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "total_tokens": total_tokens,
                    },
                }
            )
        return None

    async def awrap_tool_call(self, request, handler):
        """包装工具调用（异步）- 监控工具调用"""
        self._tool_call_count += 1
        self._stats["tool_calls"] += 1
        call_num = self._tool_call_count

        tool_name = request.tool_call["name"] if hasattr(request, "tool_call") else "unknown_tool"
        tool_args = request.tool_call["args"] if hasattr(request, "tool_call") else {}

        # 记录工具调用开始
        self._logger.info("-" * 60)
        self._logger.info(f"🔧 [Tool #{call_num}] 开始调用：{tool_name}")
        self._logger.info(
            f"   时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}"
        )
        self._logger.info(f"   参数：{tool_args}")
        self._logger.info("-" * 60)

        await self._emit_event(
            {
                "type": "tool_start",
                "timestamp": datetime.now().isoformat(),
                "call_number": call_num,
                "tool_name": tool_name,
                "input": str(tool_args)[:200],
            }
        )

        # 执行工具调用
        start_time = time.time()
        try:
            # 调用 handler 执行工具
            result = await handler(request)

            duration = time.time() - start_time
            result_preview = str(result)[:200] if result else "None"

            # 记录工具调用完成
            self._logger.info("-" * 60)
            self._logger.info(f"✅ [Tool #{call_num}] 调用完成：{tool_name}")
            self._logger.info(
                f"   时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}"
            )
            self._logger.info(f"   耗时：{duration:.3f}s")
            self._logger.info(f"   结果预览：{result_preview}...")
            self._logger.info("-" * 60)

            await self._emit_event(
                {
                    "type": "tool_end",
                    "timestamp": datetime.now().isoformat(),
                    "call_number": call_num,
                    "tool_name": tool_name,
                    "output": result_preview,
                    "duration": duration,
                }
            )

            return result

        except Exception as e:
            duration = time.time() - start_time
            self._logger.error(f"❌ [Tool #{call_num}] 调用失败：{tool_name}")
            self._logger.error(f"   错误：{e}")

            await self._emit_event(
                {
                    "type": "tool_error",
                    "timestamp": datetime.now().isoformat(),
                    "call_number": call_num,
                    "tool_name": tool_name,
                    "error": str(e),
                }
            )
            raise

    async def aafter_agent(self, state, runtime):
        """Agent 执行后（异步）"""
        duration = time.time() - self._start_time if self._start_time else 0

        self._logger.info("=" * 60)
        self._logger.info("🏁 Agent 执行完成")
        self._logger.info("=" * 60)
        self._logger.info(f"   总耗时：{duration:.2f}s")
        self._logger.info(f"   LLM 调用：{self._stats['llm_calls']} 次")
        self._logger.info(f"   工具调用：{self._stats['tool_calls']} 次")
        self._logger.info(
            f"   Token 使用：输入={self._stats['input_tokens']}, 输出={self._stats['output_tokens']}, 总计={self._stats['total_tokens']}"
        )
        self._logger.info("=" * 60)

        await self._emit_event(
            {
                "type": "complete",
                "timestamp": datetime.now().isoformat(),
                "llm_calls": self._stats["llm_calls"],
                "tool_calls": self._stats["tool_calls"],
                "total_tokens": self._stats["total_tokens"],
                "input_tokens": self._stats["input_tokens"],
                "output_tokens": self._stats["output_tokens"],
                "duration": duration,
            }
        )
        return None

    def get_summary(self):
        """获取统计摘要（同步方法，用于外部调用）"""
        return {
            "llm_calls": self._stats["llm_calls"],
            "tool_calls": self._stats["tool_calls"],
            "total_tokens": self._stats["total_tokens"],
            "input_tokens": self._stats["input_tokens"],
            "output_tokens": self._stats["output_tokens"],
            "duration": time.time() - self._start_time if self._start_time else 0,
        }


class GenericAgent:
    """通用 Agent 类"""

    def __init__(
        self,
        api_key: str,
        tools: List[BaseTool],
        system_prompt: Optional[str] = None,
        enable_monitor: bool = True,
        model_provider: str = "deepseek",
        model_name: str = "deepseek-chat",
        auto_export: bool = False,
        event_callback=None,
    ):
        self.api_key = api_key
        self.tools = tools
        self.system_prompt = system_prompt
        self.enable_monitor = enable_monitor
        self.model_provider = model_provider
        self.model_name = model_name
        self.auto_export = auto_export
        self.event_callback = event_callback
        self.llm = self._create_llm()
        self.middleware = self._create_middleware()
        self.graph = self._create_graph()

    def _create_llm(self) -> BaseChatModel:
        return init_chat_model(
            model=self.model_name,
            model_provider=self.model_provider,
            api_key=self.api_key,
            temperature=0.7,
            max_tokens=4096,
        )

    def _create_middleware(self):
        return (
            [MonitoringMiddleware(event_callback=self.event_callback)]
            if self.enable_monitor
            else []
        )

    def _export_conversation(self, state: AgentState) -> Dict[str, Any]:
        messages = state.get("messages", [])
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        export_path = EXPORTS_DIR / f"conversation_{timestamp}.md"
        md = f"# 对话记录\n\n**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n**模型**: {self.model_name}\n\n---\n\n"
        for msg in messages:
            msg_type = type(msg).__name__
            content = getattr(msg, "content", "")
            if msg_type == "SystemMessage":
                md += f"## 🤖 系统\n{content}\n\n"
            elif msg_type == "HumanMessage":
                md += f"## 👤 用户\n{content}\n\n"
            elif msg_type == "AIMessage":
                md += f"## 🤖 助手\n{content}\n\n"
            elif msg_type == "ToolMessage":
                md += f"## 🔧 工具\n{content}\n\n"
        md += "---\n\n*此文件由 AI 自动生成*\n"
        export_path.write_text(md, encoding="utf-8")
        logger.info(f"对话已导出：{export_path}")
        return {"export_requested": False, "export_path": str(export_path)}

    def _create_graph(self):
        """创建 Agent 图 - 去掉总结节点，改为条件性调用总结技能"""
        from langgraph.graph import StateGraph, END

        built_in_agent = langchain_create_agent(
            model=self.llm,
            tools=self.tools,
            system_prompt=self.system_prompt,
            middleware=self.middleware,
        )

        workflow = StateGraph(AgentState)

        # 只添加 agent 和 export 节点
        workflow.add_node("agent", built_in_agent)
        workflow.add_node("export", self._export_conversation)

        workflow.set_entry_point("agent")

        # agent -> export -> END（根据条件）
        workflow.add_conditional_edges(
            "agent",
            lambda s: "export"
            if self.auto_export or s.get("export_requested")
            else "end",
            {"export": "export", "end": END},
        )
        workflow.add_edge("export", END)

        return workflow.compile()

    def should_summarize(
        self, response: str, user_input: str, tool_call_count: int = 0
    ) -> bool:
        """判断是否需要总结回复"""
        from skill_loader import get_skill_loader

        loader = get_skill_loader()
        return loader.should_summarize_response(response, user_input, tool_call_count)

    async def _generate_summary(
        self, conversation_messages: List[BaseMessage], user_input: str
    ) -> str:
        """生成 Markdown 格式的总结"""
        # 构建总结 prompt
        context = "\n".join(
            [
                f"{'👤' if isinstance(msg, HumanMessage) else '🤖'} {getattr(msg, 'content', '')[:500]}"
                for msg in conversation_messages[-10:]  # 最近 10 条消息
            ]
        )

        summary_prompt = f"""请将以下对话内容总结为结构化的 Markdown 格式。

要求：
1. 提取关键信息（时间、地点、事件、数据等）
2. 使用清晰的标题和列表
3. 包含明确的结论或建议
4. 适合保存和分享

对话内容：
{context}

请输出 Markdown 格式的总结：
"""

        summary_response = await self.llm.ainvoke(
            [HumanMessage(content=summary_prompt)]
        )
        return summary_response.content

    def _build_messages(
        self, user_input: str, conversation_history=None, skills_to_load=None
    ):
        from skill_loader import get_skill_loader

        messages = []
        if self.system_prompt:
            if skills_to_load:
                loader = get_skill_loader()
                system_content = loader.generate_system_prompt(
                    skills_to_load=skills_to_load, include_details=True
                )
            else:
                system_content = self.system_prompt
            messages.append(SystemMessage(content=system_content))
        if conversation_history:
            for msg in conversation_history:
                if isinstance(msg, dict):
                    role, content = msg.get("role", ""), msg.get("content", "")
                    if role == "user":
                        messages.append(HumanMessage(content=content))
                    elif role == "assistant":
                        messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=user_input))
        return messages

    async def ainvoke(
        self,
        user_input: str,
        conversation_history=None,
        recursion_limit: int = 15,
        export=None,
        skills_to_load=None,
    ):
        messages = self._build_messages(
            user_input, conversation_history, skills_to_load
        )
        config = {"recursion_limit": recursion_limit}
        initial_state = {
            "messages": messages,
            "export_requested": export if export is not None else False,
            "export_path": None,
            "loaded_skills": skills_to_load or [],
            "skill_details_loaded": bool(skills_to_load),
        }
        result = await self.graph.ainvoke(initial_state, config=config)
        messages_result = result.get("messages", [])
        response = messages_result[-1].content if messages_result else ""

        # 判断是否需要总结（在返回前）
        tool_call_count = sum(
            1
            for msg in messages_result
            if hasattr(msg, "tool_calls") and getattr(msg, "tool_calls", None)
        )

        if self.should_summarize(response, user_input, tool_call_count):
            logger.info(f"检测到复杂回复，自动生成总结...")
            summary = await self._generate_summary(messages_result, user_input)

            # 保存总结到文件
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            summary_path = EXPORTS_DIR / f"summary_{timestamp}.md"
            summary_path.write_text(summary, encoding="utf-8")
            logger.info(f"总结已保存：{summary_path}")

            # 将总结添加到回复中
            response = f"{response}\n\n---\n\n📋 **已为您生成总结**:\n\n{summary}\n\n> 💾 总结已保存到：`{summary_path}`"

        return {
            "response": response,
            "export_path": result.get("export_path"),
            "messages": messages_result,
        }

    def invoke(
        self,
        user_input: str,
        conversation_history=None,
        recursion_limit: int = 15,
        export=None,
        skills_to_load=None,
    ):
        return asyncio.run(
            self.ainvoke(
                user_input,
                conversation_history,
                recursion_limit,
                export,
                skills_to_load,
            )
        )

    def get_monitor_summary(self):
        return self.middleware[0].get_summary() if self.middleware else None


def get_chinese_system_prompt() -> str:
    return """你是一位多功能 AI 助手，擅长使用各种工具为用户提供帮助。

## 可用技能
- **旅行规划**: 协调票务查询和地图导航，提供完整的旅行计划
- **火车票查询**: 12306 实时余票查询，支持高铁/动车/普速列车
- **地图服务**: 高德地图位置搜索、路线规划、周边查询

## 工具使用规则
1. 按需调用
2. 参数完整
3. 使用完整工具名
4. 解释结果
5. 错误处理

## 回答要求
1. 使用中文回答
2. 清晰、准确、有帮助
"""


def create_agent(
    api_key: str,
    tools: List[BaseTool],
    system_prompt: Optional[str] = None,
    enable_monitor: bool = True,
    model_provider: str = "deepseek",
    model_name: str = "deepseek-chat",
    auto_export: bool = False,
    event_callback=None,
):
    return GenericAgent(
        api_key=api_key,
        tools=tools,
        system_prompt=system_prompt or get_chinese_system_prompt(),
        enable_monitor=enable_monitor,
        model_provider=model_provider,
        model_name=model_name,
        auto_export=auto_export,
        event_callback=event_callback,
    )
