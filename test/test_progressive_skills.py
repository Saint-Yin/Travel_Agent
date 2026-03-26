#!/usr/bin/env python3
"""
测试渐进式技能加载功能
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from skill_loader import get_skill_loader


def test_progressive_loading():
    """测试渐进式加载"""
    print("=" * 80)
    print("渐进式技能加载测试")
    print("=" * 80)
    print()

    loader = get_skill_loader()

    # 1. 初始状态：只加载元数据
    print("1️⃣  初始状态：只加载技能元数据")
    print("-" * 80)
    initial_prompt = loader.generate_system_prompt()
    print(f"System Prompt 长度：{len(initial_prompt)} 字符")
    print(f"已加载技能数：{len(loader.skills)}")
    print("\n初始 Prompt 前 500 字符:")
    print(initial_prompt[:500])
    print("...\n")

    # 2. 按需加载单个技能（不含详情）
    print("2️⃣  按需加载单个技能（元数据）")
    print("-" * 80)
    skill = loader.load_skill_on_demand("12306_ticket_query")
    if skill:
        print(f"✅ 已加载技能：{skill.name}")
        print(f"   描述：{skill.description}")
        print(f"   文件大小：{len(skill.full_content)} 字符")
    print()

    # 3. 生成带技能详情的 prompt
    print("3️⃣  生成包含技能详情的 System Prompt")
    print("-" * 80)
    detailed_prompt = loader.generate_system_prompt(
        skills_to_load=["12306_ticket_query"],
        include_details=True,
    )
    print(f"详细 Prompt 长度：{len(detailed_prompt)} 字符")
    print(f"相比初始增加了：{len(detailed_prompt) - len(initial_prompt)} 字符")
    print("\n详细 Prompt 节选（1000-1500 字符）:")
    print(detailed_prompt[1000:1500])
    print("...\n")

    # 4. 加载多个技能
    print("4️⃣  加载多个技能详情")
    print("-" * 80)
    multi_skill_prompt = loader.generate_system_prompt(
        skills_to_load=["12306_ticket_query", "amap_route_planning"],
        include_details=True,
    )
    print(f"多技能 Prompt 长度：{len(multi_skill_prompt)} 字符")
    print(f"相比初始增加了：{len(multi_skill_prompt) - len(initial_prompt)} 字符")
    print()

    # 5. 获取单个技能详情（用于增量追加）
    print("5️⃣  获取单个技能详情（用于增量追加）")
    print("-" * 80)
    skill_detail = loader.get_skill_detail_for_prompt("amap_route_planning")
    if skill_detail:
        print(f"技能详情长度：{len(skill_detail)} 字符")
        print(f"\n详情节选前 300 字符:")
        print(skill_detail[:300])
        print("...\n")

    # 6. 使用增量提示词
    print("6️⃣  使用增量提示词追加")
    print("-" * 80)
    base = loader.generate_system_prompt()
    incremental = base + "\n\n" + skill_detail if skill_detail else base
    print(f"追加后总长度：{len(incremental)} 字符")
    print()

    print("=" * 80)
    print("✅ 渐进式加载测试完成!")
    print("=" * 80)


if __name__ == "__main__":
    test_progressive_loading()
