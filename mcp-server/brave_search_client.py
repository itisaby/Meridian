"""
Brave Search MCP Client
Spawns the official @modelcontextprotocol/server-brave-search as a subprocess
and communicates via JSON-RPC 2.0 over stdin/stdout.
"""
import asyncio
import json
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger("meridian-mcp.brave-search")


class BraveSearchMCPClient:
    """MCP client that connects to the Brave Search MCP server via stdio."""

    def __init__(self):
        self.process: Optional[asyncio.subprocess.Process] = None
        self._request_id = 0
        self._initialized = False

    async def start(self) -> bool:
        """Start the Brave Search MCP server subprocess."""
        brave_api_key = os.getenv("BRAVE_API_KEY")
        if not brave_api_key:
            logger.warning("BRAVE_API_KEY not set, Brave Search will be unavailable")
            return False

        try:
            env = os.environ.copy()
            env["BRAVE_API_KEY"] = brave_api_key

            self.process = await asyncio.create_subprocess_exec(
                "npx", "-y", "@modelcontextprotocol/server-brave-search",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )

            # Perform MCP initialize handshake
            init_result = await self._send_request("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "meridian-mcp-client",
                    "version": "1.0.0"
                }
            })

            if init_result is not None:
                # Send initialized notification
                await self._send_notification("notifications/initialized", {})
                self._initialized = True
                logger.info("Brave Search MCP server started and initialized")
                return True

            logger.error("Failed to initialize Brave Search MCP server")
            return False

        except FileNotFoundError:
            logger.error("npx not found. Install Node.js to use Brave Search.")
            return False
        except Exception as e:
            logger.error(f"Failed to start Brave Search MCP server: {e}")
            return False

    async def search(self, query: str, count: int = 5) -> List[Dict[str, Any]]:
        """Search the web using Brave Search via MCP."""
        if not self._initialized or not self.process:
            logger.warning("Brave Search not initialized, returning empty results")
            return []

        try:
            result = await self._send_request("tools/call", {
                "name": "brave_web_search",
                "arguments": {
                    "query": query,
                    "count": count
                }
            })

            if result and "content" in result:
                # Parse the text content from Brave Search response
                search_results = []
                for content_item in result["content"]:
                    if content_item.get("type") == "text":
                        try:
                            parsed = json.loads(content_item["text"])
                            if isinstance(parsed, list):
                                search_results.extend(parsed)
                            elif isinstance(parsed, dict):
                                # Brave Search returns web results in a specific format
                                web_results = parsed.get("web", {}).get("results", [])
                                if web_results:
                                    search_results.extend(web_results)
                                else:
                                    search_results.append(parsed)
                        except json.JSONDecodeError:
                            # Plain text result
                            search_results.append({
                                "title": "Search Result",
                                "description": content_item["text"],
                                "url": ""
                            })
                return search_results

            return []

        except Exception as e:
            logger.error(f"Brave Search error: {e}")
            return []

    async def stop(self):
        """Terminate the Brave Search MCP server subprocess."""
        if self.process:
            try:
                self.process.terminate()
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self.process.kill()
            except Exception as e:
                logger.error(f"Error stopping Brave Search MCP server: {e}")
            finally:
                self.process = None
                self._initialized = False

    async def _send_request(self, method: str, params: Dict) -> Optional[Dict]:
        """Send a JSON-RPC 2.0 request and wait for response."""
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

            # Read response line
            response_line = await asyncio.wait_for(
                self.process.stdout.readline(),
                timeout=30.0
            )

            if response_line:
                response = json.loads(response_line.decode().strip())
                if "error" in response:
                    logger.error(f"JSON-RPC error: {response['error']}")
                    return None
                return response.get("result")

            return None

        except asyncio.TimeoutError:
            logger.error(f"Timeout waiting for response to {method}")
            return None
        except Exception as e:
            logger.error(f"Error sending request {method}: {e}")
            return None

    async def _send_notification(self, method: str, params: Dict):
        """Send a JSON-RPC 2.0 notification (no response expected)."""
        if not self.process or not self.process.stdin:
            return

        notification = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params
        }

        try:
            notification_bytes = json.dumps(notification).encode() + b"\n"
            self.process.stdin.write(notification_bytes)
            await self.process.stdin.drain()
        except Exception as e:
            logger.error(f"Error sending notification {method}: {e}")
