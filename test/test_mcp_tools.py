#!/usr/bin/env python3
"""
测试脚本 - 列出所有 MCP 工具及其描述信息
"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from mcp_tools import MCPToolsManager
from logger import get_logger

logger = get_logger("test_tools")


async def list_all_tools():
    """列出所有 MCP 工具"""
    print("=" * 80)
    print("MCP 工具列表")
    print("=" * 80)
    print()

    manager = MCPToolsManager()

    try:
        # 初始化工具
        tools = await manager.initialize()

        print(f"✅ 成功加载 {len(tools)} 个工具\n")

        # 按服务器分组
        tools_by_server = {}
        for tool in tools:
            # 从工具名提取服务器名 (格式：server__tool_name)
            parts = tool.name.split("__")
            server = parts[0] if len(parts) > 1 else "unknown"

            if server not in tools_by_server:
                tools_by_server[server] = []
            tools_by_server[server].append(tool)

        # 按服务器输出
        for server, server_tools in sorted(tools_by_server.items()):
            print("-" * 80)
            print(f"📦 服务器：{server}")
            print("-" * 80)
            print(f"工具数量：{len(server_tools)}\n")

            for i, tool in enumerate(server_tools, 1):
                print(f"  {i}. {tool.name}")
                print(f"     描述：{tool.description or '无描述'}")

                # 显示参数信息
                if hasattr(tool, "args_schema") and tool.args_schema:
                    try:
                        if hasattr(tool.args_schema, "model_json_schema"):
                            # Pydantic v2
                            schema = tool.args_schema.model_json_schema()
                        elif hasattr(tool.args_schema, "schema"):
                            # Pydantic v1
                            schema = tool.args_schema.schema()
                        else:
                            schema = {}

                        properties = schema.get("properties", {})
                        required = schema.get("required", [])

                        if properties:
                            print(f"     参数:")
                            for param_name, param_info in properties.items():
                                param_type = param_info.get("type", "any")
                                param_desc = param_info.get("description", "无描述")
                                is_required = "✓" if param_name in required else "○"
                                print(
                                    f"       [{is_required}] {param_name} ({param_type}): {param_desc}"
                                )
                    except Exception as e:
                        print(f"     参数：无法解析 ({e})")

                print()

        # 汇总统计
        print("=" * 80)
        print("📊 统计汇总")
        print("=" * 80)
        print(f"服务器数量：{len(tools_by_server)}")
        print(f"工具总数：{len(tools)}")
        print(f"\n各服务器工具分布:")
        for server, server_tools in sorted(tools_by_server.items()):
            print(f"  - {server}: {len(server_tools)} 个工具")

        print("\n" + "=" * 80)

    except Exception as e:
        print(f"❌ 加载工具失败：{e}")
        logger.error(f"加载工具失败：{e}", exc_info=True)
        return False

    return True


async def export_tools_json():
    """导出工具信息为 JSON 文件"""
    print("\n正在导出工具信息到 JSON 文件...")

    manager = MCPToolsManager()
    tools = await manager.initialize()

    tools_data = []
    for tool in tools:
        tool_info = {
            "name": tool.name,
            "description": tool.description,
            "server": tool.name.split("__")[0] if "__" in tool.name else "unknown",
        }

        if hasattr(tool, "args_schema") and tool.args_schema:
            schema = tool.args_schema.schema()
            tool_info["parameters"] = {
                "properties": schema.get("properties", {}),
                "required": schema.get("required", []),
            }

        tools_data.append(tool_info)

    # 导出到文件
    import json

    output_file = Path(__file__).parent / "tools_export.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(tools_data, f, ensure_ascii=False, indent=2)

    print(f"✅ 工具信息已导出到：{output_file}")
    print(f"   共 {len(tools_data)} 个工具")


async def main():
    """主函数"""
    print("\n" + "=" * 80)
    print("🔧 MCP 工具信息查看器")
    print("=" * 80)
    print()

    # 列出所有工具
    success = await list_all_tools()

    if success:
        # 自动导出 JSON
        await export_tools_json()

    print("\n测试完成!\n")


if __name__ == "__main__":
    asyncio.run(main())
