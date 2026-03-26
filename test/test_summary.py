#!/usr/bin/env python3
"""
测试对话总结功能
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent import create_agent
from skill_loader import get_skill_loader


async def test_summary():
    """测试对话总结功能"""
    print("=" * 80)
    print("对话总结功能测试")
    print("=" * 80)
    print()

    # 创建 Agent
    loader = get_skill_loader()
    system_prompt = loader.generate_system_prompt()

    agent = create_agent(
        api_key="test-key",
        tools=[],
        system_prompt=system_prompt,
        enable_monitor=False,
        auto_export=True,  # 启用自动导出（会触发总结）
    )

    print(f"✅ Agent 创建成功")
    print(f"   Graph nodes: {list(agent.graph.nodes.keys())}")
    print()

    # 模拟对话
    conversation = [
        {"role": "user", "content": "你好，我想从北京到上海旅行，请帮我规划一下"},
        {
            "role": "assistant",
            "content": "好的！我很乐意帮您规划北京到上海的旅行。请问：\n\n1. 您计划什么时候出发？\n2. 打算在上海停留几天？\n3. 有什么特别想去的地方吗？\n4. 预算大概是多少？\n\n根据您的回答，我可以为您查询火车票并制定详细的行程计划。",
        },
        {
            "role": "user",
            "content": "明天出发，停留 2 天，想去外滩和迪士尼，预算 2000 元",
        },
    ]

    print("📝 模拟对话内容:")
    print("-" * 80)
    for msg in conversation:
        role = "👤 用户" if msg["role"] == "user" else "🤖 助手"
        print(f"{role}: {msg['content'][:100]}...")
    print()

    # 调用总结功能
    print("📋 调用总结功能...")
    print("-" * 80)

    # 构建状态
    from agent import AgentState
    from langchain_core.messages import HumanMessage, AIMessage

    messages = [HumanMessage(content=conversation[0]["content"])]
    for msg in conversation[1:]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        else:
            messages.append(AIMessage(content=msg["content"]))

    initial_state: AgentState = {
        "messages": messages,
        "export_requested": True,
        "export_path": None,
        "loaded_skills": [],
        "skill_details_loaded": False,
    }

    # 执行总结
    result = await agent.graph.ainvoke(initial_state)

    # 获取总结内容
    messages_result = result.get("messages", [])
    if len(messages_result) > 1:
        summary = messages_result[-1].content
        export_path = result.get("export_path")

        print(f"✅ 总结完成")
        print(f"   总结长度：{len(summary)} 字符")
        print(f"   导出路径：{export_path}")
        print()

        # 显示总结内容
        print("📄 总结内容预览:")
        print("-" * 80)
        print(summary[:1500])
        if len(summary) > 1500:
            print("\n...(内容过长，已截断)")
        print()

        # 显示导出文件位置
        if export_path:
            print(f"📁 总结文件已保存：{export_path}")
    else:
        print("❌ 总结失败：未获取到总结内容")

    print()
    print("=" * 80)
    print("测试完成!")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_summary())
