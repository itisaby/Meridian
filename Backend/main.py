# Meridian Backend Skeleton
# File: main.py

from fastapi import FastAPI, HTTPException, Header, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import asyncio
import json
import uuid
from datetime import datetime
import sqlite3
import aiofiles
import httpx
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

from app.mcp_orchestrator import MCPOrchestrator

# Initialize FastAPI app
app = FastAPI(title="Meridian API", version="1.0.0")


@app.on_event("startup")
async def startup_event():
    """Initialize MCP orchestrator on startup."""
    app.state.mcp = MCPOrchestrator()
    try:
        await app.state.mcp.start()
    except Exception as e:
        print(f"Warning: MCP orchestrator failed to start: {e}")
        # Non-fatal — app can still run without MCP servers


@app.on_event("shutdown")
async def shutdown_event():
    """Clean up MCP orchestrator on shutdown."""
    if hasattr(app.state, "mcp"):
        await app.state.mcp.stop()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers from app/routes/
from app.routes import (
    auth as auth_router_mod,
    repositories,
    devops_culture,
    ai_analysis,
    ai_test,
    projects,
    projects_multi_repo,
    manager,
    professional,
    collaboration,
    analysis,
    learning_paths,
)
app.include_router(auth_router_mod.router)
app.include_router(repositories.router)
app.include_router(devops_culture.router)
app.include_router(ai_analysis.router)
app.include_router(ai_test.router)
app.include_router(projects.router)
app.include_router(projects_multi_repo.router)
app.include_router(manager.router)
app.include_router(professional.router)
app.include_router(collaboration.router)
app.include_router(analysis.router)
app.include_router(learning_paths.router)

# Database setup
def init_db():
    conn = sqlite3.connect('meridian.db')
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL,
            skills TEXT,
            github_id TEXT,
            github_login TEXT,
            avatar_url TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # Add github columns to existing tables (migration-safe)
    github_columns = [
        ("github_id", "TEXT"), ("github_login", "TEXT"), ("avatar_url", "TEXT"),
        ("github_username", "TEXT"), ("github_avatar_url", "TEXT"),
        ("github_bio", "TEXT"), ("github_location", "TEXT"),
        ("github_company", "TEXT"), ("github_blog", "TEXT"),
        ("github_public_repos", "INTEGER DEFAULT 0"),
        ("github_followers", "INTEGER DEFAULT 0"),
        ("github_following", "INTEGER DEFAULT 0"),
        ("github_access_token", "TEXT"),
    ]
    for col, coltype in github_columns:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {coltype}")
        except sqlite3.OperationalError:
            pass  # column already exists
    
    # Repositories table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS repositories (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            repo_url TEXT NOT NULL,
            repo_name TEXT,
            analysis_data TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Learning paths table — schema owned by learning_paths_service.init_database()
    
    # Collaboration sessions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS collaboration_sessions (
            id TEXT PRIMARY KEY,
            repo_id TEXT,
            participants TEXT,
            session_data TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (repo_id) REFERENCES repositories (id)
        )
    ''')
    
    conn.commit()
    conn.close()

# Initialize database on startup
init_db()
# Also run the more complete init_db from database module (adds ai_analyses, user_profiles, etc.)
from app.database import init_db as db_init_db
db_init_db()

# Pydantic models (defined in app/models.py, imported here for backward compat)
from app.models import (
    User, UserLogin, UserSignup, UserResponse, AuthResponse,
    GitHubAuth, RoleUpdate, Repository, RepositoryResponse,
    AnalysisRequest, CollaborationSession,
)

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        if session_id not in self.active_connections:
            self.active_connections[session_id] = []
        self.active_connections[session_id].append(websocket)

    def disconnect(self, websocket: WebSocket, session_id: str):
        if session_id in self.active_connections:
            self.active_connections[session_id].remove(websocket)
            if not self.active_connections[session_id]:
                del self.active_connections[session_id]

    async def broadcast_to_session(self, session_id: str, message: dict):
        if session_id in self.active_connections:
            for connection in self.active_connections[session_id]:
                try:
                    await connection.send_text(json.dumps(message))
                except:
                    pass

manager = ConnectionManager()

# Simulated MCP Client (replace with actual MCP implementation later)
class MCPClient:
    def __init__(self):
        self.servers = {
            "github": "mock_github_server",
            "aws": "mock_aws_server",
            "learning": "mock_learning_server"
        }
    
    async def call_tool(self, server: str, tool: str, params: dict) -> dict:
        # Mock MCP responses - replace with actual MCP calls during hackathon
        await asyncio.sleep(0.5)  # Simulate API delay
        
        if server == "github" and tool == "analyze_repository":
            return {
                "repo_health": 72,
                "issues_found": [
                    "Missing error handling in deployment script",
                    "Hardcoded credentials in config file",
                    "No proper logging configuration"
                ],
                "deployment_readiness": 68,
                "complexity_score": 45
            }
        
        elif server == "learning" and tool == "generate_learning_path":
            persona = params.get("persona", "student")
            if persona == "student":
                return {
                    "path": [
                        {"module": "Environment Variables", "duration": "30 min", "priority": "high"},
                        {"module": "Basic Docker", "duration": "2 hours", "priority": "high"},
                        {"module": "CI/CD Fundamentals", "duration": "1.5 hours", "priority": "medium"}
                    ],
                    "estimated_completion": "4 hours"
                }
            elif persona == "professional":
                return {
                    "suggestions": [
                        "Implement proper secret management",
                        "Add comprehensive error handling",
                        "Set up monitoring and alerting"
                    ],
                    "complexity": "intermediate"
                }
            else:  # manager
                return {
                    "team_insights": [
                        "Team needs Docker training",
                        "Security practices need improvement",
                        "Estimated fix time: 3-4 hours"
                    ],
                    "risk_level": "medium"
                }
        
        return {"status": "success", "data": "mock_response"}

mcp_client = MCPClient()

# AI Analysis Service (simplified)
class AIService:
    def __init__(self):
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "demo_key")
    
    async def analyze_with_persona(self, repo_data: dict, persona: str, context: dict) -> dict:
        # Simulate AI analysis - replace with actual OpenAI calls
        await asyncio.sleep(1)
        
        if persona == "student":
            return {
                "type": "learning_focused",
                "message": "I see several learning opportunities in your project!",
                "suggestions": [
                    "Let's start with environment configuration - this is a common issue",
                    "I'll create a step-by-step tutorial for Docker deployment",
                    "Here's a practice scenario based on your code"
                ],
                "learning_path": context.get("learning_path", {}),
                "difficulty": "beginner-friendly"
            }
        
        elif persona == "professional":
            return {
                "type": "technical_analysis",
                "message": "Infrastructure analysis complete. Here are optimization recommendations:",
                "suggestions": [
                    "Implement HashiCorp Vault for secret management",
                    "Add proper error boundaries in your deployment pipeline",
                    "Consider implementing blue-green deployment strategy"
                ],
                "technical_debt": 34,
                "estimated_fix_time": "3-4 hours"
            }
        
        else:  # manager
            return {
                "type": "team_insights",
                "message": "Team performance and project health analysis:",
                "insights": [
                    "Development velocity: 73% of team average",
                    "Knowledge gap identified in containerization",
                    "Recommend pairing junior dev with senior for this task"
                ],
                "team_health": 78,
                "recommended_actions": ["Schedule Docker workshop", "Assign mentor"]
            }

ai_service = AIService()

# API Routes

@app.get("/")
async def root():
    return {"message": "Meridian API is running!", "version": "1.0.0"}

# WebSocket endpoint for real-time collaboration
@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await manager.connect(websocket, session_id)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            # Add timestamp and broadcast to session
            message["timestamp"] = datetime.now().isoformat()
            await manager.broadcast_to_session(session_id, message)
            
    except WebSocketDisconnect:
        manager.disconnect(websocket, session_id)

# --- MCP Agent Endpoints ---

class AgentQueryRequest(BaseModel):
    query: str
    system_prompt: Optional[str] = None
    model: str = "claude-sonnet-4-20250514"

@app.post("/agent/query")
async def agent_query(request: AgentQueryRequest):
    """
    Send a natural language query to the Claude-powered MCP agent.
    Claude autonomously decides which MCP tools to call across all servers.
    """
    mcp = getattr(app.state, "mcp", None)
    if not mcp or not mcp._started:
        raise HTTPException(status_code=503, detail="MCP orchestrator not running")

    result = await mcp.agent_query(
        query=request.query,
        system_prompt=request.system_prompt,
        model=request.model,
    )
    return result

@app.get("/agent/status")
async def agent_status():
    """Get the status of the MCP orchestrator and all connected servers."""
    mcp = getattr(app.state, "mcp", None)
    if not mcp:
        return {"started": False, "servers": {}}
    return mcp.get_status()

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
        "database": "connected"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)