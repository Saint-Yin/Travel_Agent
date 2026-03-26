"""
Skill 加载器 - 从 skills 目录动态加载技能配置
支持按需加载和热插拔
"""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import markdown
import yaml

from schemas import SkillConfig


class SkillLoader:
    """Skill 加载器"""

    def __init__(self, skills_dir: Optional[Path] = None):
        self.skills_dir = skills_dir or Path(__file__).parent.parent / "skills"
        self.skills: Dict[str, SkillConfig] = {}
        self.mcp_configs: Dict[str, Dict[str, Any]] = {}
        self._metadata_cache: Dict[str, Dict[str, str]] = {}

    def load_all_skills(self) -> Dict[str, SkillConfig]:
        """加载所有技能文件"""
        self.skills = {}
        self._metadata_cache = {}

        for md_file in self.skills_dir.glob("*.md"):
            config = self._parse_skill_file(md_file)
            if config:
                self.skills[config.name] = config
                self._metadata_cache[config.name] = {
                    "name": config.name,
                    "description": config.description,
                }

        ref_dir = self.skills_dir / "reference"
        if ref_dir.exists():
            for md_file in ref_dir.glob("*.md"):
                config = self._parse_skill_file(md_file)
                if config:
                    self.skills[config.name] = config
                    self._metadata_cache[config.name] = {
                        "name": config.name,
                        "description": config.description,
                    }

        return self.skills

    def get_skill_metadata(self) -> List[Dict[str, str]]:
        """获取所有技能的元数据（用于系统提示词）"""
        if not self._metadata_cache:
            self.load_all_skills()

        return list(self._metadata_cache.values())

    def load_skill_on_demand(self, skill_name: str) -> Optional[SkillConfig]:
        """按需加载单个技能"""
        if skill_name in self.skills:
            return self.skills[skill_name]

        skill_file = self.skills_dir / f"{skill_name}.md"
        if not skill_file.exists():
            ref_file = self.skills_dir / "reference" / f"{skill_name}.md"
            if ref_file.exists():
                skill_file = ref_file
            else:
                return None

        config = self._parse_skill_file(skill_file)
        if config:
            self.skills[skill_name] = config
            self._metadata_cache[skill_name] = {
                "name": config.name,
                "description": config.description,
            }

        return config

    def _parse_skill_file(self, file_path: Path) -> Optional[SkillConfig]:
        """解析技能文件"""
        content = file_path.read_text(encoding="utf-8")
        frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)

        if not frontmatter_match:
            return None

        metadata = yaml.safe_load(frontmatter_match.group(1)) or {}
        mcp_config = self._extract_mcp_config(content)

        return SkillConfig(
            name=metadata.get("name", file_path.stem),
            description=metadata.get("description", ""),
            mcp=metadata.get("mcp"),
            mcp_servers=metadata.get("mcp_servers", []),
            env=metadata.get("env", []),
            mcp_config=mcp_config,
            file_path=file_path,
            full_content=content,
        )

    def _extract_mcp_config(self, content: str) -> Optional[Dict[str, Any]]:
        """从内容中提取 MCP 配置"""
        pattern = r"##\s*MCP\s*配置\s*\n```json\s*\n(.*?)\n```"
        match = re.search(pattern, content, re.DOTALL)

        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                return None
        return None

    def get_mcp_configs(self) -> Dict[str, Dict[str, Any]]:
        """获取 MCP 服务器配置"""
        if not self.skills:
            self.load_all_skills()

        self.mcp_configs = {}

        for skill in self.skills.values():
            if skill.mcp_config and "mcpServers" in skill.mcp_config:
                self.mcp_configs.update(skill.mcp_config["mcpServers"])
            elif skill.mcp:
                self.mcp_configs[skill.mcp] = self._get_default_mcp_config(skill.mcp)

            for server in skill.mcp_servers:
                if server not in self.mcp_configs:
                    self.mcp_configs[server] = self._get_default_mcp_config(server)

        self._apply_env_vars()
        return self.mcp_configs

    def _get_default_mcp_config(self, mcp_name: str) -> Dict[str, Any]:
        """获取默认 MCP 配置"""
        defaults = {
            "12306-mcp": {
                "command": "npx",
                "args": ["-y", "12306-mcp"],
                "transport": "stdio",
            },
            "amap-maps": {
                "command": "npx",
                "args": ["-y", "@amap/amap-maps-mcp-server"],
                "transport": "stdio",
                "env": {"AMAP_MAPS_API_KEY": "${AMAP_MAPS_API_KEY}"},
            },
        }
        return defaults.get(
            mcp_name,
            {
                "command": "npx",
                "args": ["-y", mcp_name],
                "transport": "stdio",
            },
        )

    def _apply_env_vars(self) -> None:
        """应用环境变量"""
        for config in self.mcp_configs.values():
            if "env" in config:
                for key, value in config["env"].items():
                    if (
                        isinstance(value, str)
                        and value.startswith("${")
                        and value.endswith("}")
                    ):
                        env_var = value[2:-1]
                        config["env"][key] = os.getenv(env_var, "")

    def generate_system_prompt(
        self,
        skills_to_load: Optional[List[str]] = None,
        include_details: bool = False,
        incremental_prompt: Optional[str] = None,
    ) -> str:
        """生成系统提示词（支持渐进式加载）

        Args:
            skills_to_load: 指定要加载的技能列表，None 表示只加载元数据
            include_details: 是否包含技能详细内容（默认 False，只包含元数据）
            incremental_prompt: 增量提示词（用于追加已加载的技能详情）

        Returns:
            系统提示词
        """
        # 按需加载技能
        if skills_to_load:
            for skill_name in skills_to_load:
                self.load_skill_on_demand(skill_name)
        elif not self.skills:
            self.load_all_skills()

        # 获取技能元数据（始终包含）
        skills_meta = "\n".join(
            [
                f"- {skill['name']}: {skill['description']}"
                for skill in self.get_skill_metadata()
            ]
        )

        # 基础提示词
        base_prompt = f"""你是一位多功能 AI 助手，可以使用各种技能和工具为用户提供帮助。

## 可用技能（元数据）

{skills_meta}

## 工具使用规则

1. **按需调用**: 只在需要获取实时信息或执行特定操作时调用工具
2. **参数完整**: 调用工具前确保从用户输入中提取了所有必需参数
3. **使用完整工具名**: 工具名称包含服务器前缀（例如：`12306__query_tickets`）
4. **解释结果**: 将工具输出转换为用户友好的回答
5. **错误处理**: 如果工具调用失败，告知用户并建议替代方案

## 最佳实践

- 保持 helpful、准确、简洁
- 当用户请求模糊时主动询问澄清问题
- 使用可用工具提供最新信息
- 保持友好和专业的语气
- 使用中文回答用户问题
"""

        # 如果需要包含技能详细内容
        if include_details and skills_to_load:
            skill_details = []
            for skill_name in skills_to_load:
                skill = self.skills.get(skill_name)
                if skill:
                    # 只提取工具的详细描述部分（跳过 frontmatter）
                    content = skill.full_content
                    # 移除 frontmatter
                    content = re.sub(
                        r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL
                    )
                    skill_details.append(f"\n## 📋 技能详情：{skill_name}\n\n{content}")

            detailed_prompt = base_prompt + "\n".join(skill_details)
            return detailed_prompt

        # 如果有增量提示词，追加到基础提示词
        if incremental_prompt:
            return base_prompt + "\n\n" + incremental_prompt

        return base_prompt

    def get_skill_detail_for_prompt(self, skill_name: str) -> Optional[str]:
        """获取单个技能的详细内容（用于追加到 system prompt）

        Args:
            skill_name: 技能名称

        Returns:
            技能详细内容（已格式化），如果技能不存在则返回 None
        """
        skill = self.load_skill_on_demand(skill_name)
        if not skill:
            return None

        # 移除 frontmatter
        content = re.sub(
            r"^---\s*\n.*?\n---\s*\n", "", skill.full_content, flags=re.DOTALL
        )
        return f"\n## 📋 技能详情：{skill_name}\n\n{content}"

    def detect_skills_from_input(self, user_input: str) -> List[str]:
        """根据用户输入自动检测需要加载的技能"""
        if not self.skills:
            self.load_all_skills()

        skills_to_load = []
        user_input_lower = user_input.lower()

        skill_keywords = {
            "12306_ticket_query": [
                "火车",
                "高铁",
                "动车",
                "票",
                "12306",
                "车次",
                "余票",
                "出发",
                "到达",
                "车站",
                "中转",
                "经停",
                "订票",
                "购票",
            ],
            "amap_route_planning": [
                "路线",
                "导航",
                "地图",
                "高德",
                "驾车",
                "步行",
                "骑行",
                "公交",
                "地铁",
                "距离",
                "位置",
                "周边",
                "搜索",
                "天气",
                "怎么走",
                "去哪里",
                "在哪",
                "定位",
                "规划",
            ],
            "travel_plan": [
                "旅行",
                "旅游",
                "行程",
                "计划",
                "规划",
                "攻略",
                "游玩",
                "景点",
                "住宿",
                "酒店",
                "预算",
                "几天",
                "停留",
            ],
            "result_summarizer": ["总结", "保存", "导出", "markdown"],
        }

        for skill_name, keywords in skill_keywords.items():
            if skill_name in self.skills:
                if any(keyword in user_input_lower for keyword in keywords):
                    skills_to_load.append(skill_name)

        return list(set(skills_to_load))

    def should_summarize_response(self, response: str, user_input: str, tool_call_count: int = 0) -> bool:
        """判断是否需要总结 AI 回复"""
        # 条件 1: 用户明确要求总结
        summary_keywords = ["总结", "保存", "导出", "markdown", "生成文档"]
        if any(kw in user_input.lower() for kw in summary_keywords):
            return True

        # 条件 2: 多次工具调用（复杂任务）
        if tool_call_count >= 2:
            return True

        # 条件 3: 回复长度超过阈值且包含结构化内容
        if len(response) >= 50:
            has_list = response.count("\n- ") >= 3 or response.count("\n1.") >= 2
            has_paragraphs = response.count("\n") >= 5
            if has_list or has_paragraphs:
                planning_keywords = ["规划", "方案", "行程", "路线", "预算", "安排", "计划", "建议"]
                if any(kw in response for kw in planning_keywords):
                    return True

        # 条件 4: 旅行规划特定检测
        travel_indicators = ["旅行", "旅游", "行程", "车票", "酒店", "景点", "交通", "住宿"]
        if any(kw in response for kw in travel_indicators):
            if len(response) >= 50 and (response.count("\n") >= 4 or response.count("。") >= 3):
                return True

        return False

    def detect_skills_from_input(self, user_input: str) -> List[str]:
        """根据用户输入自动检测需要加载的技能"""
        if not self.skills:
            self.load_all_skills()

        skills_to_load = []
        user_input_lower = user_input.lower()

        skill_keywords = {
            "12306_ticket_query": [
                "火车",
                "高铁",
                "动车",
                "票",
                "12306",
                "车次",
                "余票",
                "出发",
                "到达",
                "车站",
                "中转",
                "经停",
                "订票",
                "购票",
            ],
            "amap_route_planning": [
                "路线",
                "导航",
                "地图",
                "高德",
                "驾车",
                "步行",
                "骑行",
                "公交",
                "地铁",
                "距离",
                "位置",
                "周边",
                "搜索",
                "天气",
                "怎么走",
                "去哪里",
                "在哪",
                "定位",
                "规划",
            ],
            "travel_plan": [
                "旅行",
                "旅游",
                "行程",
                "计划",
                "规划",
                "攻略",
                "游玩",
                "景点",
                "住宿",
                "酒店",
                "预算",
                "几天",
                "停留",
            ],
            "result_summarizer": ["总结", "保存", "导出", "markdown"],
        }

        for skill_name, keywords in skill_keywords.items():
            if skill_name in self.skills:
                if any(keyword in user_input_lower for keyword in keywords):
                    skills_to_load.append(skill_name)

        return list(set(skills_to_load))

    def generate_progressive_prompt(
        self,
        user_input: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        loaded_skills: Optional[List[str]] = None,
    ) -> str:
        """生成渐进式 system prompt（自动检测需要加载的技能）"""
        detected_skills = self.detect_skills_from_input(user_input)
        new_skills = [s for s in detected_skills if s not in (loaded_skills or [])]

        if new_skills:
            return self.generate_system_prompt(
                skills_to_load=new_skills, include_details=True
            )
        else:
            return self.generate_system_prompt()


_loader: Optional[SkillLoader] = None


def get_skill_loader() -> SkillLoader:
    """获取全局 SkillLoader 实例"""
    global _loader
    if _loader is None:
        _loader = SkillLoader()
        _loader.load_all_skills()
    return _loader


def get_system_prompt() -> str:
    """获取系统提示词"""
    return get_skill_loader().generate_system_prompt()
