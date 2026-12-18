#!/usr/bin/env python3
"""
Minimal MCP server test to isolate the issue.
"""

from mcp.server import FastMCP

# Create a minimal MCP server
mcp = FastMCP(name="test-server")

@mcp.tool()
async def test_tool(message: str) -> str:
    """A simple test tool."""
    return f"Test response: {message}"

if __name__ == "__main__":
    mcp.run()