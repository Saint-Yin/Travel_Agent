#!/usr/bin/env python3
"""
测试 Agent LLM 响应
直接测试 Agent 的 invoke 功能，不需要 WebSocket 服务器
"""

import os
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from agent import create_agent
from skill_loader import get_skill_loader
from logger import get_logger

logger = get_logger("test_agent")


def test_basic_response():
    """测试基本对话响应"""
    print("=" * 60)
    print("测试 1: 基本对话响应")
    print("=" * 60)

    skill_loader = get_skill_loader()
    system_prompt = skill_loader.generate_system_prompt()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("⚠️  DEEPSEEK_API_KEY 未设置，跳过实际 LLM 调用测试")
        print("   请设置环境变量后重试：export DEEPSEEK_API_KEY=your_key")
        return False

    print("创建 Agent...")
    agent = create_agent(
        api_key=api_key,
        tools=[],  # 无工具模式
        system_prompt=system_prompt,
        enable_monitor=True,
    )
    print(f"✅ Agent 创建成功")
    print(f"   Middleware: {len(agent.middleware)} 个")
    print()

    # 测试对话
    test_cases = [
        ("你好，请介绍一下你自己", "自我介绍"),
        ("你擅长什么？", "能力询问"),
        ("请用一句话总结", "简短回复"),
    ]

    for i, (question, description) in enumerate(test_cases, 1):
        print(f"-" * 60)
        print(f"测试 {i}: {description}")
        print(f"问题：{question}")
        print("-" * 60)

        try:
            response = agent.invoke(
                user_input=question,
                conversation_history=None,
                recursion_limit=10,
            )

            print(f"✅ 回复成功 (长度：{len(response)} 字符)")
            print(
                f"\n回复内容:\n{response[:300]}{'...' if len(response) > 300 else ''}\n"
            )

            # 显示监控统计
            summary = agent.get_monitor_summary()
            if summary:
                print(f"监控统计:")
                print(f"  - LLM 调用：{summary.get('llm_calls', 0)} 次")
                print(f"  - 工具调用：{summary.get('tool_calls', 0)} 次")
                print(f"  - Token 使用：{summary.get('total_tokens', 0)}")
                print(f"  - 耗时：{summary.get('duration', 0):.2f}s")

        except Exception as e:
            print(f"❌ 测试失败：{e}")
            logger.error(f"测试失败：{e}", exc_info=True)
            return False

        print()

    return True


def test_context_memory():
    """测试上下文记忆"""
    print("=" * 60)
    print("测试 2: 上下文记忆")
    print("=" * 60)

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("⚠️  DEEPSEEK_API_KEY 未设置，跳过测试")
        return False

    skill_loader = get_skill_loader()
    system_prompt = skill_loader.generate_system_prompt()

    agent = create_agent(
        api_key=api_key,
        tools=[],
        system_prompt=system_prompt,
        enable_monitor=True,
    )

    # 第一轮对话
    print("\n第一轮：告诉 AI 一个信息")
    q1 = "我喜欢吃苹果，请记住这个"
    print(f"问：{q1}")
    r1 = agent.invoke(q1)
    print(f"答：{r1[:100]}...\n")

    # 第二轮对话 - 测试记忆
    print("第二轮：询问刚才的信息")
    q2 = "我刚才说我喜歡什么水果？"
    print(f"问：{q2}")
    r2 = agent.invoke(
        q2,
        conversation_history=[
            {"role": "user", "content": q1},
            {"role": "assistant", "content": r1},
        ],
    )
    print(f"答：{r2[:200]}...\n")

    # 检查是否记住
    if "苹果" in r2:
        print("✅ 上下文记忆正常！AI 记住了之前的对话")
        return True
    else:
        print("⚠️  AI 可能没有记住上下文")
        return False


def test_middleware_logging():
    """测试中间件日志记录"""
    print("=" * 60)
    print("测试 3: 中间件日志记录")
    print("=" * 60)

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("⚠️  DEEPSEEK_API_KEY 未设置，跳过测试")
        return False

    agent = create_agent(
        api_key=api_key,
        tools=[],
        system_prompt="You are a helpful assistant.",
        enable_monitor=True,
    )

    # 执行一次调用
    agent.invoke("你好")

    # 获取监控摘要
    summary = agent.get_monitor_summary()

    print("\n监控摘要:")
    print(f"  - LLM 调用次数：{summary.get('llm_calls', 0)}")
    print(f"  - 工具调用次数：{summary.get('tool_calls', 0)}")
    print(f"  - 总 Token 使用：{summary.get('total_tokens', 0)}")
    print(f"  - 总耗时：{summary.get('duration', 0):.2f}s")
    print(f"  - 事件记录数：{len(summary.get('events', []))}")

    if summary.get("llm_calls", 0) > 0:
        print("\n✅ 中间件日志记录正常")
        return True
    else:
        print("\n⚠️  中间件可能未正确记录")
        return False


def main():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("🧪 Agent 测试套件")
    print("=" * 60 + "\n")

    results = []

    # 测试 1: 基本响应
    results.append(("基本对话响应", test_basic_response()))

    # 测试 2: 上下文记忆
    results.append(("上下文记忆", test_context_memory()))

    # 测试 3: 中间件日志
    results.append(("中间件日志", test_middleware_logging()))

    # 汇总结果
    print("\n" + "=" * 60)
    print("📊 测试汇总")
    print("=" * 60)

    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败/跳过"
        print(f"{status} - {name}")

    total = len([r for r in results if r[1]])
    print(f"\n通过：{total}/{len(results)}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
