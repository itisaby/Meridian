"""
MCP Orchestrator — Claude Agent SDK Edition

Uses the Anthropic SDK's agentic tool-use loop to let Claude autonomously
orchestrate tool calls across multiple MCP servers (Meridian + Brave Search).

Architecture:
  1. Spawn MCP servers as stdio subprocesses
  2. Discover tools from each server via tools/list
  3. Convert MCP tool schemas → Anthropic tool definitions
  4. Send user query + tools to Claude → Claude decides which to call
  5. Execute tool calls on the correct MCP server
  6. Feed results back → Claude produces final answer

This replaces manual routing logic with Claude's reasoning.
"""
import asyncio
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

import anthropic

logger = logging.getLogger("meridian.mcp-orchestrator")


class MCPServerConnection:
    """Manages a single MCP server subprocess connection via stdio JSON-RPC."""

    def __init__(self, name: str, command: List[str], env: Optional[Dict[str, str]] = None):
        self.name = name
        self.command = command
        self.env = env or {}
        self.process: Optional[asyncio.subprocess.Process] = None
        self._request_id = 0
        self._initialized = False
        self._tools_cache: List[Dict] = []

    async def start(self) -> bool:
        """Start the MCP server subprocess and perform initialize handshake."""
        try:
            full_env = os.environ.copy()
            full_env.update(self.env)

            self.process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=full_env,
            )

            result = await self._send_request("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "meridian-orchestrator",
                    "version": "2.0.0"
                }
            })

            if result is not None:
                await self._send_notification("notifications/initialized", {})
                self._initialized = True
                # Cache available tools
                self._tools_cache = await self._fetch_tools()
                logger.info(f"MCP server '{self.name}' started — {len(self._tools_cache)} tools available")
                return True

            logger.error(f"Failed to initialize MCP server '{self.name}'")
            return False

        except FileNotFoundError:
            logger.error(f"Command not found for MCP server '{self.name}': {self.command}")
            return False
        except Exception as e:
            logger.error(f"Failed to start MCP server '{self.name}': {e}")
            return False

    async def _fetch_tools(self) -> List[Dict]:
        """Fetch tool definitions from the MCP server."""
        result = await self._send_request("tools/list", {})
        if result and "tools" in result:
            return result["tools"]
        return []

    @property
    def tools(self) -> List[Dict]:
        """Get cached tool definitions."""
        return self._tools_cache

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Optional[Dict]:
        """Call a tool on this MCP server."""
        if not self._initialized:
            return None
        return await self._send_request("tools/call", {
            "name": tool_name,
            "arguments": arguments
        })

    async def read_resource(self, uri: str) -> Optional[str]:
        """Read a resource from this server."""
        if not self._initialized:
            return None
        result = await self._send_request("resources/read", {"uri": uri})
        if result and "contents" in result:
            contents = result["contents"]
            if contents and len(contents) > 0:
                return contents[0].get("text", "")
        return None

    async def get_prompt(self, name: str, arguments: Dict[str, str]) -> Optional[Dict]:
        """Get a prompt template from this server."""
        if not self._initialized:
            return None
        return await self._send_request("prompts/get", {
            "name": name,
            "arguments": arguments
        })

    async def stop(self):
        """Terminate the server subprocess."""
        if self.process:
            try:
                self.process.terminate()
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self.process.kill()
            except Exception as e:
                logger.error(f"Error stopping MCP server '{self.name}': {e}")
            finally:
                self.process = None
                self._initialized = False
                self._tools_cache = []

    @property
    def is_running(self) -> bool:
        return self._initialized and self.process is not None

    async def _send_request(self, method: str, params: Dict) -> Optional[Dict]:
        """Send JSON-RPC 2.0 request and await response."""
        if not self.process or not self.process.stdin or not self.process.stdout:
            return None

        self._request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params
        }

        try:
            request_bytes = json.dumps(request).encode() + b"\n"
            self.process.stdin.write(request_bytes)
            await self.process.stdin.drain()

            response_line = await asyncio.wait_for(
                self.process.stdout.readline(),
                timeout=30.0
            )

            if response_line:
                response = json.loads(response_line.decode().strip())
                if "error" in response:
                    err = response["error"]
                    logger.warning(f"[{self.name}] JSON-RPC error in {method}: {err}")
                    # Return error as a result so Claude can see what went wrong
                    return {"error": err.get("message", str(err)), "isError": True}
                return response.get("result")
            return None

        except asyncio.TimeoutError:
            logger.error(f"[{self.name}] Timeout waiting for {method}")
            return None
        except Exception as e:
            logger.error(f"[{self.name}] Error in {method}: {e}")
            return None

    async def _send_notification(self, method: str, params: Dict):
        """Send JSON-RPC 2.0 notification (no response expected)."""
        if not self.process or not self.process.stdin:
            return
        notification = {"jsonrpc": "2.0", "method": method, "params": params}
        try:
            data = json.dumps(notification).encode() + b"\n"
            self.process.stdin.write(data)
            await self.process.stdin.drain()
        except Exception as e:
            logger.error(f"[{self.name}] Notification error: {e}")


class MCPOrchestrator:
    """
    Claude-powered multi-server MCP orchestrator.

    Instead of manually routing tool calls, Claude decides which MCP tools
    to invoke and composes the results — true agentic orchestration.

    Manages:
    - Meridian MCP server (15 custom tools + resources + prompts)
    - Brave Search MCP server (web search)
    """

    def __init__(self):
        self.servers: Dict[str, MCPServerConnection] = {}
        self._started = False
        self._tool_registry: Dict[str, str] = {}  # tool_name -> server_name
        self._anthropic_tools: List[Dict] = []
        self._client: Optional[anthropic.AsyncAnthropic] = None

    async def start(self):
        """Start all MCP servers and build the unified tool registry."""
        if self._started:
            return

        # Initialize Anthropic client
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if api_key:
            self._client = anthropic.AsyncAnthropic(api_key=api_key)
        else:
            logger.warning("ANTHROPIC_API_KEY not set — Claude agent mode disabled, falling back to direct tool calls")

        # Meridian MCP server
        mcp_server_dir = os.path.join(os.path.dirname(__file__), "../../mcp-server")
        server_py = os.path.join(mcp_server_dir, "server.py")

        self.servers["meridian"] = MCPServerConnection(
            name="meridian",
            command=[sys.executable, server_py],
            env={"MERIDIAN_DB_PATH": os.getenv("MERIDIAN_DB_PATH", "")}
        )

        # GitHub MCP server (official)
        github_token = os.getenv("GITHUB_TOKEN")
        if github_token:
            self.servers["github"] = MCPServerConnection(
                name="github",
                command=["npx", "-y", "@modelcontextprotocol/server-github"],
                env={"GITHUB_PERSONAL_ACCESS_TOKEN": github_token}
            )

        # Brave Search MCP server
        brave_api_key = os.getenv("BRAVE_API_KEY")
        if brave_api_key:
            self.servers["brave-search"] = MCPServerConnection(
                name="brave-search",
                command=["npx", "-y", "@modelcontextprotocol/server-brave-search"],
                env={"BRAVE_API_KEY": brave_api_key}
            )

        # Start all servers concurrently
        start_tasks = [server.start() for server in self.servers.values()]
        results = await asyncio.gather(*start_tasks, return_exceptions=True)

        for server_name, result in zip(self.servers.keys(), results):
            if isinstance(result, Exception):
                logger.error(f"Failed to start {server_name}: {result}")
            elif not result:
                logger.warning(f"MCP server '{server_name}' failed to initialize")

        # Build unified tool registry: map each tool to its server
        self._tool_registry.clear()
        self._anthropic_tools.clear()

        for server_name, server in self.servers.items():
            if not server.is_running:
                continue
            for tool in server.tools:
                tool_name = tool.get("name", "")
                # Prefix with server name to avoid collisions
                qualified_name = f"{server_name}__{tool_name}"
                self._tool_registry[qualified_name] = server_name

                # Convert MCP tool schema → Anthropic tool format
                self._anthropic_tools.append({
                    "name": qualified_name,
                    "description": f"[{server_name}] {tool.get('description', '')}",
                    "input_schema": tool.get("inputSchema", {"type": "object", "properties": {}})
                })

        self._started = True
        logger.info(
            f"MCPOrchestrator started: {len(self.servers)} servers, "
            f"{len(self._anthropic_tools)} tools registered"
        )

    async def stop(self):
        """Stop all MCP server connections."""
        stop_tasks = [server.stop() for server in self.servers.values()]
        await asyncio.gather(*stop_tasks, return_exceptions=True)
        self.servers.clear()
        self._tool_registry.clear()
        self._anthropic_tools.clear()
        self._started = False
        logger.info("MCPOrchestrator stopped")

    # --- Claude Agent Mode ---

    async def agent_query(
        self,
        query: str,
        system_prompt: Optional[str] = None,
        max_turns: int = 10,
        model: str = "claude-sonnet-4-20250514",
    ) -> Dict[str, Any]:
        """
        Send a query to Claude with all MCP tools available.
        Claude autonomously decides which tools to call and composes the final answer.

        This is the agentic tool-use loop:
        1. Send query + tool definitions to Claude
        2. If Claude returns tool_use blocks, execute them on the right MCP server
        3. Send tool results back
        4. Repeat until Claude returns a final text response

        Args:
            query: Natural language query
            system_prompt: Optional system instructions
            model: Claude model to use
            max_turns: Maximum agentic turns to prevent runaway loops

        Returns:
            Dict with 'response' (text), 'tool_calls' (list), 'turns' (int)
        """
        if not self._client:
            # Fallback to direct tool execution without Claude
            return await self._fallback_query(query)

        if not self._anthropic_tools:
            return {"response": "No MCP tools available.", "tool_calls": [], "turns": 0}

        messages = [{"role": "user", "content": query}]
        tool_calls_log = []
        turns = 0

        default_system = (
            "You are Meridian's AI assistant with access to DevOps learning tools. "
            "You can search YouTube for tutorials, search the web for articles, "
            "enrich learning paths with real content, and perform DevOps analysis. "
            "Use the available tools to answer the user's question. "
            "Always prefer using tools to provide real, actionable data."
        )

        while turns < max_turns:
            turns += 1

            try:
                response = await self._client.messages.create(
                    model=model,
                    max_tokens=4096,
                    system=system_prompt or default_system,
                    messages=messages,
                    tools=self._anthropic_tools,
                )
            except anthropic.APIError as e:
                logger.error(f"Anthropic API error: {e}")
                return {"response": f"AI service error: {e}", "tool_calls": tool_calls_log, "turns": turns}

            # Check if Claude wants to use tools
            if response.stop_reason == "tool_use":
                # Process all tool_use blocks
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        qualified_name = block.name
                        tool_input = block.input

                        # Execute on the correct MCP server
                        result = await self._execute_tool(qualified_name, tool_input)

                        tool_calls_log.append({
                            "tool": qualified_name,
                            "input": tool_input,
                            "result_preview": str(result)[:200],
                        })

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result) if isinstance(result, (dict, list)) else str(result),
                        })

                # Add assistant message and tool results to conversation
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_results})

            elif response.stop_reason == "end_turn":
                # Claude is done — extract final text
                text_parts = [block.text for block in response.content if hasattr(block, "text")]
                return {
                    "response": "\n".join(text_parts),
                    "tool_calls": tool_calls_log,
                    "turns": turns,
                }
            else:
                # Unexpected stop reason
                text_parts = [block.text for block in response.content if hasattr(block, "text")]
                return {
                    "response": "\n".join(text_parts) or "No response generated.",
                    "tool_calls": tool_calls_log,
                    "turns": turns,
                }

        return {
            "response": "Max turns reached. Partial results may be available in tool_calls.",
            "tool_calls": tool_calls_log,
            "turns": turns,
        }

    async def _execute_tool(self, qualified_name: str, arguments: Dict[str, Any]) -> Any:
        """Execute a tool call on the correct MCP server."""
        server_name = self._tool_registry.get(qualified_name)
        if not server_name:
            return {"error": f"Unknown tool: {qualified_name}"}

        server = self.servers.get(server_name)
        if not server or not server.is_running:
            return {"error": f"Server '{server_name}' is not running"}

        # Strip the server prefix to get the actual MCP tool name
        actual_tool_name = qualified_name.split("__", 1)[1] if "__" in qualified_name else qualified_name

        result = await server.call_tool(actual_tool_name, arguments)
        if result is None:
            return {"error": "Tool execution returned no result"}

        # Extract text content from MCP response
        if isinstance(result, dict) and "content" in result:
            texts = []
            for item in result["content"]:
                if isinstance(item, dict) and item.get("type") == "text":
                    try:
                        texts.append(json.loads(item["text"]))
                    except (json.JSONDecodeError, TypeError):
                        texts.append(item["text"])
            return texts[0] if len(texts) == 1 else texts

        return result

    # --- Direct Tool Calls (no Claude) ---

    async def call_tool(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> Optional[Dict]:
        """Directly route a tool call to a specific MCP server (no Claude reasoning)."""
        server = self.servers.get(server_name)
        if not server:
            return {"error": f"Unknown server: {server_name}"}
        if not server.is_running:
            return {"error": f"Server '{server_name}' is not running"}
        return await server.call_tool(tool_name, arguments)

    async def search_and_enrich(
        self,
        query: str,
        content_type: str = "article",
        max_results: int = 5,
    ) -> Dict[str, Any]:
        """
        Multi-server content search. If Claude is available, uses agentic mode.
        Otherwise falls back to direct tool calls.
        """
        if self._client:
            # Let Claude orchestrate
            result = await self.agent_query(
                f"Find {max_results} {content_type} resources about '{query}'. "
                f"Search both YouTube and the web. Return structured results with "
                f"title, URL, description, and source for each resource."
            )
            return {
                "query": query,
                "content_type": content_type,
                "combined_resources": [],  # Claude's response has the structured data
                "agent_response": result.get("response", ""),
                "tool_calls": result.get("tool_calls", []),
                "sources": [tc["tool"].split("__")[0] for tc in result.get("tool_calls", [])],
                "total_results": len(result.get("tool_calls", [])),
            }

        # Fallback: direct tool calls without Claude
        return await self._direct_search_and_enrich(query, content_type, max_results)

    async def _direct_search_and_enrich(
        self, query: str, content_type: str, max_results: int
    ) -> Dict[str, Any]:
        """Direct multi-server search without Claude reasoning."""
        results: Dict[str, Any] = {
            "query": query,
            "content_type": content_type,
            "sources": [],
            "combined_resources": [],
            "total_results": 0,
        }

        # Brave Search
        brave = self.servers.get("brave-search")
        if brave and brave.is_running:
            brave_result = await brave.call_tool("brave_web_search", {
                "query": f"{query} {content_type} tutorial",
                "count": max_results
            })
            if brave_result and "content" in brave_result:
                for item in brave_result["content"]:
                    if item.get("type") == "text":
                        try:
                            parsed = json.loads(item["text"])
                            web_results = parsed.get("web", {}).get("results", []) if isinstance(parsed, dict) else parsed if isinstance(parsed, list) else []
                            for wr in web_results:
                                results["combined_resources"].append({
                                    "title": wr.get("title", ""),
                                    "url": wr.get("url", ""),
                                    "description": wr.get("description", wr.get("snippet", "")),
                                    "resource_type": content_type,
                                    "source": "brave_search",
                                })
                        except (json.JSONDecodeError, TypeError):
                            pass
                results["sources"].append("brave-search")

        # YouTube via Meridian
        meridian = self.servers.get("meridian")
        if meridian and meridian.is_running:
            yt_result = await meridian.call_tool("fetch_youtube_tutorials", {
                "topic": query, "max_results": max_results, "user_id": "orchestrator"
            })
            if yt_result and "content" in yt_result:
                for item in yt_result["content"]:
                    if item.get("type") == "text":
                        try:
                            parsed = json.loads(item["text"])
                            for r in parsed.get("resources", []):
                                results["combined_resources"].append({
                                    "title": r.get("title", ""),
                                    "url": r.get("url", ""),
                                    "description": r.get("description", ""),
                                    "resource_type": "video",
                                    "source": "youtube",
                                })
                        except (json.JSONDecodeError, TypeError):
                            pass
                results["sources"].append("meridian")

        results["total_results"] = len(results["combined_resources"])
        return results

    async def _fallback_query(self, query: str) -> Dict[str, Any]:
        """Handle queries when Claude is not available."""
        result = await self._direct_search_and_enrich(query, "article", 5)
        return {
            "response": f"Found {result['total_results']} resources (direct mode, no Claude reasoning).",
            "tool_calls": [],
            "turns": 0,
            "resources": result["combined_resources"],
        }

    def get_status(self) -> Dict[str, Any]:
        """Get orchestrator status."""
        return {
            "started": self._started,
            "claude_agent_enabled": self._client is not None,
            "total_tools": len(self._anthropic_tools),
            "servers": {
                name: {
                    "running": server.is_running,
                    "tools_count": len(server.tools),
                }
                for name, server in self.servers.items()
            }
        }
