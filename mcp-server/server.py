import asyncio
import json
import logging
import os
import sqlite3
from typing import Any, Dict, List, Optional, Sequence
from dataclasses import dataclass

import google.generativeai as genai
import httpx
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    ListToolsRequest,
    TextContent,
    Tool,
    Resource,
    ResourceTemplate,
    Prompt,
    PromptArgument,
    PromptMessage,
    GetPromptResult,
)
from dotenv import load_dotenv

# Import content fetching tools
from content_tools import (
    fetch_youtube_tutorials,
    search_learning_content,
    enrich_learning_path,
    shutdown_brave_client,
)

# Import tool implementations
from professional_tools import (
    advanced_troubleshooting,
    performance_optimization,
    best_practices_audit,
    advanced_learning_suggestions
)
from manager_tools import (
    team_collaboration_insights,
    team_learning_analysis,
    project_health_overview,
    resource_allocation_suggestions,
    project_risk_assessment,
    team_performance_optimization
)
from devops_culture_tools import (
    devops_culture_assessment,
    personalized_devops_guidance
)

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("meridian-mcp")

# Configure Gemini AI
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

@dataclass
class UserContext:
    """User context for role-based access control"""
    user_id: str
    role: str  # 'student', 'professional', 'manager'
    github_username: Optional[str] = None
    email: Optional[str] = None


# --- Server-level state (used by handlers) ---

db_path = os.getenv("MERIDIAN_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../Backend/meridian.db")
backend_url = "http://localhost:8000"
gemini_model = genai.GenerativeModel('gemini-2.5-flash')

# Create the MCP server
server = Server("meridian-mcp")


# --- Helper functions used by tool handlers ---

async def get_user_context(user_id: str) -> Optional[UserContext]:
    """Get user context from database"""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, role, github_username, email FROM users WHERE id = ?",
            (user_id,)
        )
        result = cursor.fetchone()
        conn.close()
        if result:
            return UserContext(user_id=result[0], role=result[1], github_username=result[2], email=result[3])
        return None
    except Exception as e:
        logger.error(f"Error getting user context: {e}")
        return None

async def get_repository_context(repo_name: str, user_id: str) -> Optional[Dict]:
    """Get repository analysis data"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{backend_url}/ai/analysis-history",
                params={"repo": repo_name, "user_id": user_id}
            )
            if response.status_code == 200:
                analyses = response.json()
                return analyses[0] if analyses else None
            return None
    except Exception as e:
        logger.error(f"Error getting repository context: {e}")
        return None

async def call_gemini(prompt: str, context: Dict = None) -> str:
    """Call Gemini AI with context"""
    try:
        if context:
            context_str = json.dumps(context, indent=2)
            full_prompt = f"Context Information:\n{context_str}\n\nTask:\n{prompt}\n\nPlease provide a detailed, actionable response based on the context provided."
        else:
            full_prompt = prompt
        response = gemini_model.generate_content(full_prompt)
        return response.text
    except Exception as e:
        logger.error(f"Error calling Gemini: {e}")
        return f"Error generating AI response: {str(e)}"


# Create a "self-like" object for compatibility with existing tool functions
# that expect `self` with .call_gemini, .get_user_context, etc.
class _ServerContext:
    pass

_ctx = _ServerContext()
_ctx.db_path = db_path
_ctx.backend_url = backend_url
_ctx.gemini_model = gemini_model
_ctx.get_user_context = get_user_context
_ctx.get_repository_context = get_repository_context
_ctx.call_gemini = call_gemini


# =============================================================================
# MCP Handlers — registered via decorators
# =============================================================================

@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """List all available tools."""
    professional_tools = [
        Tool(
            name="advanced_troubleshooting",
            description="Get advanced troubleshooting suggestions for repository issues and deployment problems",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "User ID"},
                    "issue_description": {"type": "string", "description": "Description of the issue"}
                },
                "required": ["repository", "user_id", "issue_description"]
            }
        ),
        Tool(
            name="performance_optimization",
            description="Get performance optimization recommendations for your codebase",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "User ID"},
                    "focus_area": {"type": "string", "description": "Specific area to optimize (optional)"}
                },
                "required": ["repository", "user_id"]
            }
        ),
        Tool(
            name="best_practices_audit",
            description="Audit repository for best practices violations and get improvement suggestions",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "User ID"},
                    "audit_type": {"type": "string", "description": "Type of audit (security, devops, code_quality)"}
                },
                "required": ["repository", "user_id"]
            }
        ),
        Tool(
            name="advanced_learning_suggestions",
            description="Get personalized advanced learning material recommendations based on repository analysis",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "User ID"},
                    "skill_focus": {"type": "string", "description": "Specific skill area to focus on (optional)"}
                },
                "required": ["repository", "user_id"]
            }
        ),
    ]

    manager_tools = [
        Tool(
            name="team_collaboration_insights",
            description="Analyze team collaboration patterns and get improvement suggestions",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "Manager User ID"},
                    "team_size": {"type": "integer", "description": "Number of team members (optional)"}
                },
                "required": ["repository", "user_id"]
            }
        ),
        Tool(
            name="team_learning_analysis",
            description="Analyze team learning patterns and identify skill gaps",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "Manager User ID"},
                    "repositories": {"type": "array", "items": {"type": "string"}, "description": "List of team repositories"}
                },
                "required": ["user_id"]
            }
        ),
        Tool(
            name="project_health_overview",
            description="Get comprehensive project health assessment and risk analysis",
            inputSchema={
                "type": "object",
                "properties": {
                    "repository": {"type": "string", "description": "Repository name (owner/repo)"},
                    "user_id": {"type": "string", "description": "Manager User ID"},
                    "timeframe": {"type": "string", "description": "Analysis timeframe (30d, 90d, 6m)"}
                },
                "required": ["repository", "user_id"]
            }
        ),
        Tool(
            name="resource_allocation_suggestions",
            description="Get team resource allocation and capacity planning recommendations",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "Manager User ID"},
                    "team_repositories": {"type": "array", "items": {"type": "string"}, "description": "Team repositories"},
                    "upcoming_projects": {"type": "string", "description": "Description of upcoming projects (optional)"}
                },
                "required": ["user_id"]
            }
        ),
    ]

    devops_tools = [
        Tool(
            name="devops_culture_assessment",
            description="Comprehensive AI-powered DevOps culture assessment for teams",
            inputSchema={
                "type": "object",
                "properties": {
                    "assessment_context": {"type": "object", "description": "Team assessment context including team info, responses, and metrics"},
                    "analysis_type": {"type": "string", "description": "Type of analysis: comprehensive, quick, focused", "enum": ["comprehensive", "quick", "focused"]}
                },
                "required": ["assessment_context"]
            }
        ),
        Tool(
            name="personalized_devops_guidance",
            description="Generate personalized DevOps learning and improvement guidance",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_context": {"type": "object", "description": "User context including profile, projects, and assessments"},
                    "guidance_type": {"type": "string", "description": "Type of guidance: comprehensive, learning_path, skills_focus", "enum": ["comprehensive", "learning_path", "skills_focus"]}
                },
                "required": ["user_context"]
            }
        ),
    ]

    content_tools = [
        Tool(
            name="fetch_youtube_tutorials",
            description="Fetch real YouTube tutorial videos for a given DevOps topic. Returns actual video URLs, titles, channels, and durations. No API key required.",
            inputSchema={
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Topic to search YouTube tutorials for (e.g., 'Kubernetes deployment')"},
                    "max_results": {"type": "integer", "description": "Maximum number of results (default: 5)", "default": 5},
                    "user_id": {"type": "string", "description": "User ID"}
                },
                "required": ["topic", "user_id"]
            }
        ),
        Tool(
            name="search_learning_content",
            description="Search for learning content across YouTube and web articles via Brave Search. Supports filtering by content type and difficulty level.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for learning content"},
                    "content_type": {"type": "string", "description": "Type of content to search for", "enum": ["video", "article", "documentation"]},
                    "difficulty_level": {"type": "string", "description": "Filter by difficulty level (optional)", "enum": ["beginner", "intermediate", "advanced"]},
                    "user_id": {"type": "string", "description": "User ID"}
                },
                "required": ["query", "content_type", "user_id"]
            }
        ),
        Tool(
            name="enrich_learning_path",
            description="Enrich an existing learning path with real content from YouTube videos and web articles. Replaces placeholder resources with actual links.",
            inputSchema={
                "type": "object",
                "properties": {
                    "learning_path_id": {"type": "string", "description": "ID of the learning path to enrich"},
                    "user_id": {"type": "string", "description": "User ID who owns the learning path"}
                },
                "required": ["learning_path_id", "user_id"]
            }
        ),
    ]

    return professional_tools + manager_tools + devops_tools + content_tools


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict | None) -> list[TextContent]:
    """Handle tool calls with role-based access control."""
    arguments = arguments or {}

    try:
        user_id = arguments.get("user_id")
        if not user_id:
            return [TextContent(type="text", text="Error: user_id is required for all tool calls")]

        # Professional Tools
        if name == "advanced_troubleshooting":
            result = await advanced_troubleshooting(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, issue_description=arguments.get("issue_description", "")
            )
            return result.content if hasattr(result, 'content') else [TextContent(type="text", text=str(result))]

        elif name == "performance_optimization":
            result = await performance_optimization(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, focus_area=arguments.get("focus_area")
            )
            return result.content if hasattr(result, 'content') else [TextContent(type="text", text=str(result))]

        elif name == "best_practices_audit":
            result = await best_practices_audit(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, audit_type=arguments.get("audit_type", "general")
            )
            return result.content if hasattr(result, 'content') else [TextContent(type="text", text=str(result))]

        elif name == "advanced_learning_suggestions":
            result = await advanced_learning_suggestions(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, skill_focus=arguments.get("skill_focus")
            )
            return result.content if hasattr(result, 'content') else [TextContent(type="text", text=str(result))]

        # Manager Tools
        elif name == "team_collaboration_insights":
            result = await team_collaboration_insights(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, team_size=arguments.get("team_size")
            )
            return [TextContent(type="text", text=f"# Team Collaboration Insights\n\n{result.get('analysis', result.get('error', 'Unknown error'))}")]

        elif name == "team_learning_analysis":
            result = await team_learning_analysis(
                _ctx, user_id=user_id, repositories=arguments.get("repositories")
            )
            return [TextContent(type="text", text=f"# Team Learning Analysis\n\n{result.get('analysis', result.get('error', 'Unknown error'))}")]

        elif name == "project_health_overview":
            result = await project_health_overview(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, timeframe=arguments.get("timeframe", "30d")
            )
            return [TextContent(type="text", text=f"# Project Health Overview\n\n{result.get('analysis', result.get('error', 'Unknown error'))}")]

        elif name == "resource_allocation_suggestions":
            result = await resource_allocation_suggestions(
                _ctx, user_id=user_id,
                team_repositories=arguments.get("team_repositories"),
                upcoming_projects=arguments.get("upcoming_projects")
            )
            return [TextContent(type="text", text=f"# Resource Allocation Suggestions\n\n{result.get('analysis', result.get('error', 'Unknown error'))}")]

        elif name == "project_risk_assessment":
            result = await project_risk_assessment(
                _ctx, repository=arguments.get("repository", ""),
                user_id=user_id, project_stage=arguments.get("project_stage", "active"),
                team_size=arguments.get("team_size")
            )
            return [TextContent(type="text", text=json.dumps({
                "preview": result.get("preview", "Risk assessment completed"),
                "tool": "project_risk_assessment", "execution_time": 1250,
                "analysis": result.get("risk_assessment", result.get("error", "Unknown error"))
            }))]

        elif name == "team_performance_optimization":
            result = await team_performance_optimization(
                _ctx, user_id=user_id,
                team_metrics=arguments.get("team_metrics", {}),
                team_size=arguments.get("team_size")
            )
            return [TextContent(type="text", text=json.dumps({
                "preview": result.get("preview", "Performance optimization analysis completed"),
                "tool": "team_performance_optimization", "execution_time": 1100,
                "analysis": result.get("optimization_analysis", result.get("error", "Unknown error"))
            }))]

        # DevOps Culture Tools
        elif name == "devops_culture_assessment":
            result = await devops_culture_assessment(
                assessment_context=arguments.get("assessment_context", {}),
                analysis_type=arguments.get("analysis_type", "comprehensive"),
                gemini_model=gemini_model
            )
            return [TextContent(type="text", text=json.dumps({
                "result": result,
                "preview": f"DevOps culture assessment completed for team {result.get('team_name', 'Unknown')}",
                "tool": "devops_culture_assessment", "execution_time": 2500
            }))]

        elif name == "personalized_devops_guidance":
            result = await personalized_devops_guidance(
                user_context=arguments.get("user_context", {}),
                guidance_type=arguments.get("guidance_type", "comprehensive"),
                gemini_model=gemini_model
            )
            return [TextContent(type="text", text=json.dumps({
                "result": result,
                "preview": f"Personalized DevOps guidance generated for {result.get('user_context', {}).get('name', 'user')}",
                "tool": "personalized_devops_guidance", "execution_time": 1800
            }))]

        # Content Fetching Tools
        elif name == "fetch_youtube_tutorials":
            result = await fetch_youtube_tutorials(
                topic=arguments.get("topic", ""),
                max_results=arguments.get("max_results", 5)
            )
            return [TextContent(type="text", text=json.dumps({
                "tool": "fetch_youtube_tutorials",
                "topic": arguments.get("topic", ""),
                "results_count": len(result),
                "resources": result
            }, indent=2))]

        elif name == "search_learning_content":
            result = await search_learning_content(
                query=arguments.get("query", ""),
                content_type=arguments.get("content_type", "video"),
                difficulty_level=arguments.get("difficulty_level")
            )
            return [TextContent(type="text", text=json.dumps({
                "tool": "search_learning_content",
                "query": arguments.get("query", ""),
                "content_type": arguments.get("content_type", "video"),
                "results_count": len(result),
                "resources": result
            }, indent=2))]

        elif name == "enrich_learning_path":
            result = await enrich_learning_path(
                learning_path_id=arguments.get("learning_path_id", ""),
                user_id=user_id,
                backend_url=backend_url
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as e:
        logger.error(f"Error in call_tool: {e}")
        return [TextContent(type="text", text=f"Error executing tool: {str(e)}")]


# --- MCP Resources ---

@server.list_resources()
async def handle_list_resources() -> list[Resource]:
    return [
        Resource(
            uri="meridian://learning-paths/catalog",
            name="Learning Paths Catalog",
            description="Browse all available learning paths in the Meridian platform",
            mimeType="application/json"
        ),
        Resource(
            uri="meridian://devops/maturity-framework",
            name="DORA Maturity Framework",
            description="The DORA DevOps maturity framework definition used for assessments",
            mimeType="application/json"
        ),
    ]


@server.list_resource_templates()
async def handle_list_resource_templates() -> list[ResourceTemplate]:
    return [
        ResourceTemplate(
            uriTemplate="meridian://learning-paths/{path_id}",
            name="Learning Path Details",
            description="Get a specific learning path with all its modules and resources",
            mimeType="application/json"
        ),
    ]


@server.read_resource()
async def handle_read_resource(uri: str) -> str:
    if uri == "meridian://learning-paths/catalog":
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT id, path_data, created_at FROM learning_paths ORDER BY created_at DESC LIMIT 50")
            rows = cursor.fetchall()
            conn.close()
            catalog = []
            for row in rows:
                try:
                    path_data = json.loads(row[1]) if row[1] else {}
                    catalog.append({
                        "id": row[0], "title": path_data.get("title", "Untitled"),
                        "category": path_data.get("category", "General"),
                        "difficulty_level": path_data.get("difficulty_level", "intermediate"),
                        "total_estimated_hours": path_data.get("total_estimated_hours", 0),
                        "modules_count": len(path_data.get("modules", [])),
                        "created_at": row[2],
                    })
                except json.JSONDecodeError:
                    continue
            return json.dumps({"learning_paths": catalog, "total": len(catalog)}, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    elif uri == "meridian://devops/maturity-framework":
        framework = {
            "name": "DORA DevOps Maturity Framework",
            "description": "Framework based on DORA metrics for measuring DevOps maturity",
            "dimensions": [
                {"name": "Deployment Frequency", "levels": {"elite": "On-demand (multiple deploys per day)", "high": "Between once per day and once per week", "medium": "Between once per week and once per month", "low": "Between once per month and once every six months"}},
                {"name": "Lead Time for Changes", "levels": {"elite": "Less than one hour", "high": "Between one day and one week", "medium": "Between one week and one month", "low": "Between one month and six months"}},
                {"name": "Change Failure Rate", "levels": {"elite": "0-15%", "high": "16-30%", "medium": "31-45%", "low": "46-60%"}},
                {"name": "Time to Restore Service", "levels": {"elite": "Less than one hour", "high": "Less than one day", "medium": "Between one day and one week", "low": "More than one week"}},
            ],
            "categories": ["CI/CD", "Security", "Infrastructure", "Testing", "Documentation", "Monitoring"]
        }
        return json.dumps(framework, indent=2)

    elif uri.startswith("meridian://learning-paths/"):
        path_id = uri.replace("meridian://learning-paths/", "")
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT id, user_id, path_data, created_at FROM learning_paths WHERE id = ?", (path_id,))
            row = cursor.fetchone()
            conn.close()
            if not row:
                return json.dumps({"error": f"Learning path {path_id} not found"})
            path_data = json.loads(row[2]) if row[2] else {}
            path_data["id"] = row[0]
            path_data["user_id"] = row[1]
            path_data["created_at"] = row[3]
            return json.dumps(path_data, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    return json.dumps({"error": f"Unknown resource: {uri}"})


# --- MCP Prompts ---

@server.list_prompts()
async def handle_list_prompts() -> list[Prompt]:
    return [
        Prompt(
            name="generate-learning-path",
            description="Generate a structured learning path for a DevOps topic",
            arguments=[
                PromptArgument(name="topic", description="The DevOps topic to create a learning path for", required=True),
                PromptArgument(name="skill_level", description="Current skill level: beginner, intermediate, or advanced", required=True),
                PromptArgument(name="time_budget_hours", description="Total hours available for learning", required=False),
            ]
        ),
        Prompt(
            name="enrich-resources",
            description="Find and recommend real learning resources for a module",
            arguments=[
                PromptArgument(name="module_title", description="Title of the learning module to find resources for", required=True),
                PromptArgument(name="category", description="Category like CI/CD, Security, Infrastructure", required=True),
            ]
        ),
        Prompt(
            name="devops-assessment-summary",
            description="Generate a summary of DevOps maturity assessment scores",
            arguments=[
                PromptArgument(name="scores_json", description="JSON string of assessment scores by category", required=True),
            ]
        ),
    ]


@server.get_prompt()
async def handle_get_prompt(name: str, arguments: dict[str, str] | None) -> GetPromptResult:
    arguments = arguments or {}

    if name == "generate-learning-path":
        topic = arguments.get("topic", "DevOps")
        skill_level = arguments.get("skill_level", "beginner")
        time_budget = arguments.get("time_budget_hours", "10")
        return GetPromptResult(
            description=f"Learning path for {topic}",
            messages=[PromptMessage(role="user", content=TextContent(type="text", text=f"""Create a structured learning path for the following:

Topic: {topic}
Current Skill Level: {skill_level}
Time Budget: {time_budget} hours

Please generate a comprehensive learning path with:
1. Clear learning objectives
2. Ordered modules (conceptual -> hands-on -> project)
3. For each module: Title, description, estimated time, key resources, hands-on exercises, knowledge check questions
4. Prerequisites
5. Success criteria

Focus on practical, real-world DevOps skills."""))]
        )

    elif name == "enrich-resources":
        module_title = arguments.get("module_title", "")
        category = arguments.get("category", "DevOps")
        return GetPromptResult(
            description=f"Resource recommendations for {module_title}",
            messages=[PromptMessage(role="user", content=TextContent(type="text", text=f"""Find and recommend the best learning resources for this module:

Module: {module_title}
Category: {category}

Please suggest:
1. 2-3 YouTube tutorials (with estimated durations)
2. 2-3 articles or blog posts
3. 1-2 official documentation links
4. 1 hands-on exercise or lab

Prioritize recent, reputable, practical resources."""))]
        )

    elif name == "devops-assessment-summary":
        scores_json = arguments.get("scores_json", "{}")
        return GetPromptResult(
            description="DevOps assessment summary",
            messages=[PromptMessage(role="user", content=TextContent(type="text", text=f"""Analyze the following DevOps maturity assessment scores and provide a summary:

Assessment Scores:
{scores_json}

Please provide:
1. Overall maturity level (Elite, High, Medium, Low)
2. Strongest areas
3. Areas needing improvement
4. Specific recommendations for each weak area
5. Suggested learning paths to address gaps
6. Comparison to industry benchmarks (DORA metrics)"""))]
        )

    return GetPromptResult(
        description="Unknown prompt",
        messages=[PromptMessage(role="user", content=TextContent(type="text", text=f"Unknown prompt: {name}"))]
    )


# =============================================================================
# Main entry point
# =============================================================================

async def main():
    """Main entry point"""
    try:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="meridian-mcp",
                    server_version="2.0.0",
                    capabilities=server.get_capabilities(
                        notification_options=NotificationOptions(),
                        experimental_capabilities={},
                    ),
                ),
            )
    finally:
        await shutdown_brave_client()

if __name__ == "__main__":
    asyncio.run(main())
