#!/usr/bin/env python3
"""
测试自动技能检测功能
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from skill_loader import get_skill_loader


def test_skill_detection():
    """测试技能自动检测"""
    print("=" * 80)
    print("自动技能检测测试")
    print("=" * 80)
    print()

    loader = get_skill_loader()

    # 测试用例
    test_cases = [
        # (用户输入，期望检测到的技能)
        ("我想买火车票", ["12306_ticket_query"]),
        ("明天北京到上海的高铁还有票吗", ["12306_ticket_query"]),
        ("帮我规划一下驾车路线", ["amap_route_planning"]),
        ("从这里到外滩怎么走", ["amap_route_planning"]),
        ("我想去旅行，帮我规划一下行程", ["travel_plan"]),
        ("预算 2000 元，停留 2 天", ["travel_plan"]),
        ("查一下余票", ["12306_ticket_query"]),
        ("附近的加油站", ["amap_route_planning"]),
        ("明天的天气怎么样", ["amap_route_planning"]),
        ("帮我订票，然后规划路线", ["12306_ticket_query", "amap_route_planning"]),
        ("随便聊聊", []),
        ("你好", []),
    ]

    print(f"已加载技能：{list(loader.skills.keys())}")
    print()
    print("-" * 80)
    print(f"{'测试输入':<40} {'检测结果':<35}")
    print("-" * 80)

    for user_input, expected in test_cases:
        detected = loader.detect_skills_from_input(user_input)

        # 检查是否匹配预期
        match = "✅" if set(detected) == set(expected) else "⚠️"

        detected_str = ", ".join(detected) if detected else "无"
        expected_str = ", ".join(expected) if expected else "无"

        print(f"{match} {user_input[:38]:<40} {detected_str:<35}")
        if detected != expected:
            print(f"   期望：{expected_str}")

    print("-" * 80)
    print()

    # 测试渐进式 prompt 生成
    print("=" * 80)
    print("渐进式 Prompt 生成测试")
    print("=" * 80)
    print()

    test_inputs = [
        "你好，请介绍一下你自己",
        "我想从北京到上海，帮我查一下火车票",
        "到了上海后帮我规划一下市区游玩路线",
    ]

    loaded_skills = []

    for i, user_input in enumerate(test_inputs, 1):
        print(f"\n第 {i} 轮对话:")
        print(f"用户输入：{user_input}")
        print("-" * 80)

        # 检测需要加载的技能
        detected = loader.detect_skills_from_input(user_input)
        new_skills = [s for s in detected if s not in loaded_skills]

        if new_skills:
            print(f"检测到新技能：{', '.join(new_skills)}")
            prompt = loader.generate_progressive_prompt(
                user_input=user_input,
                loaded_skills=loaded_skills,
            )
            loaded_skills.extend(new_skills)
            print(f"当前已加载技能详情：{', '.join(loaded_skills)}")
            print(f"Prompt 长度：{len(prompt)} 字符")
        else:
            print("无需加载新技能")
            prompt = loader.generate_system_prompt()
            print(f"使用基础 Prompt，长度：{len(prompt)} 字符")

    print()
    print("=" * 80)
    print("测试完成!")
    print("=" * 80)


if __name__ == "__main__":
    test_skill_detection()
