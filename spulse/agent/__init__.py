"""SPUlse for AI agents: the operations to start, drive and read a debug session, as bounded text or dicts.

``spulse ctl`` (shell) and ``spulse mcp`` (MCP server) are two thin fronts on this package; it needs no dependency.
"""
from .ops import Agent
from .session import AgentError, connect, discover, launch, stop

__all__ = ["Agent", "AgentError", "connect", "discover", "launch", "stop"]
