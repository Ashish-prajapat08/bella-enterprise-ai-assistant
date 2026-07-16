"""Agent and tool abstraction layer (§44).

This package defines the shared contracts for all BELLA agents and tools.
Every agent implements the same interface. Every tool implements the same
interface. The registry allows discovery and validation at startup.

Sub-modules:
- base.py      — Agent contract + Tool interface + ToolResult model
- registry.py  — ToolRegistry for discovery and validation
- fake.py      — FakeTool and FakeAgent for zero-network testing (§58)
"""
