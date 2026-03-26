"""
Backend package initialization
"""

from agent import create_agent, GenericAgent
from agent_manager import AgentManager
from config import settings, get_settings
from logger import get_logger
from mcp_tools import MCPToolsManager
from schemas import ConversationMessage, AgentConfig, SkillConfig
from skill_loader import SkillLoader, get_skill_loader, get_system_prompt

__all__ = [
    "create_agent",
    "GenericAgent",
    "AgentManager",
    "settings",
    "get_settings",
    "get_logger",
    "MCPToolsManager",
    "ConversationMessage",
    "AgentConfig",
    "SkillConfig",
    "SkillLoader",
    "get_skill_loader",
    "get_system_prompt",
]
