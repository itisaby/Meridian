"""
Learning Paths API Routes
Provides endpoints for personalized learning journeys based on repository analysis
"""
from fastapi import APIRouter, HTTPException, Header, Query
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
from datetime import datetime
import uuid
import sqlite3

from ..services.learning_paths_service import learning_paths_service, UserLearningGoal, UserProgress
from ..services.ai_analysis_service_sqlite import ai_analysis_service
from .auth import extract_token_from_header, get_user_from_token

router = APIRouter(prefix="/learning-paths", tags=["learning-paths"])


class CreateLearningGoalRequest(BaseModel):
    title: str
    description: str
    target_completion_date: str
    priority: str  # 'high', 'medium', 'low'
    category: str
    current_skill_level: str  # 'beginner', 'intermediate', 'advanced'
    target_skill_level: str
    motivation: str


class UpdateProgressRequest(BaseModel):
    learning_path_id: str
    module_id: str
    resource_id: Optional[str] = None
    time_spent_minutes: int
    notes: Optional[str] = None
    completed: bool = False


@router.post("/generate-from-analysis/{analysis_id}")
async def generate_learning_paths_from_analysis(
    analysis_id: str,
    authorization: str = Header(None)
):
    """
    Generate personalized learning paths based on AI repository analysis
    This is the core feature that transforms AI suggestions into structured learning journeys
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Get the AI analysis
        user_analyses = ai_analysis_service.get_user_analyses(user_id)
        analysis = None
        
        for user_analysis in user_analyses:
            if user_analysis.get('id') == analysis_id:
                analysis = user_analysis
                break
        
        if not analysis:
            raise HTTPException(status_code=404, detail="Analysis not found")
        
        # Generate learning paths from analysis
        learning_paths = learning_paths_service.create_learning_path_from_analysis(analysis, user_id)
        
        # Save learning paths to database
        saved_paths = []
        for path in learning_paths:
            if learning_paths_service.save_learning_path(path):
                saved_paths.append({
                    'id': path.id,
                    'title': path.title,
                    'description': path.description,
                    'category': path.category,
                    'difficulty_level': path.difficulty_level,
                    'total_estimated_hours': path.total_estimated_hours,
                    'modules_count': len(path.modules)
                })
        
        return {
            "status": "success",
            "message": f"Generated {len(saved_paths)} learning paths from analysis",
            "learning_paths": saved_paths,
            "analysis_id": analysis_id
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting learning path: {str(e)}")

@router.post("/{path_id}/start")
async def start_learning_path(
    path_id: str,
    authorization: str = Header(None)
):
    """
    Start a learning path — creates an initial progress record for the user
    and marks the first module as current.
    """
    try:
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")

        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")

        user_id = user_data.get("id")

        # Get the learning path to find the first module
        path_details = learning_paths_service.get_learning_path_by_id(path_id)
        if not path_details:
            raise HTTPException(status_code=404, detail="Learning path not found")

        modules = path_details.get("modules", [])
        first_module_id = modules[0]["id"] if modules else None

        if not first_module_id:
            raise HTTPException(status_code=400, detail="Learning path has no modules")

        # Create or update progress record
        success = learning_paths_service.update_user_progress(
            user_id=user_id,
            learning_path_id=path_id,
            module_id=first_module_id,
            time_spent_minutes=0,
            completed=False
        )

        if success:
            return {
                "status": "success",
                "message": "Learning path started",
                "path_id": path_id,
                "current_module_id": first_module_id,
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to start learning path")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting learning path: {str(e)}")


@router.post("/{path_id}/modules/{module_id}/start")
async def start_module(
    path_id: str,
    module_id: str,
    authorization: str = Header(None)
):
    """
    Start or resume a specific module within a learning path.
    Updates the user's current module and returns the module details with resources.
    """
    try:
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")

        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")

        user_id = user_data.get("id")

        # Validate the path and module exist
        path_details = learning_paths_service.get_learning_path_by_id(path_id)
        if not path_details:
            raise HTTPException(status_code=404, detail="Learning path not found")

        modules = path_details.get("modules", [])
        target_module = None
        for m in modules:
            if m.get("id") == module_id:
                target_module = m
                break

        if not target_module:
            raise HTTPException(status_code=404, detail="Module not found in learning path")

        # Update progress to this module
        success = learning_paths_service.update_user_progress(
            user_id=user_id,
            learning_path_id=path_id,
            module_id=module_id,
            time_spent_minutes=0,
            completed=False
        )

        if success:
            return {
                "status": "success",
                "message": f"Module started: {target_module.get('title', '')}",
                "path_id": path_id,
                "module": target_module,
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to start module")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting module: {str(e)}")


@router.post("/{path_id}/modules/{module_id}/complete")
async def complete_module(
    path_id: str,
    module_id: str,
    authorization: str = Header(None)
):
    """
    Mark a specific module as completed.
    """
    try:
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")

        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")

        user_id = user_data.get("id")

        success = learning_paths_service.update_user_progress(
            user_id=user_id,
            learning_path_id=path_id,
            module_id=module_id,
            time_spent_minutes=0,
            completed=True
        )

        if success:
            progress = learning_paths_service.get_user_progress(user_id, path_id)
            return {
                "status": "success",
                "message": "Module completed",
                "path_id": path_id,
                "module_id": module_id,
                "progress": progress,
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to complete module")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error completing module: {str(e)}")


@router.post("/goals")
async def create_learning_goal(goal_data: dict):
    """Create a new learning goal"""
    try:
        # Create UserLearningGoal object
        goal = UserLearningGoal(
            id=str(uuid.uuid4()),
            user_id=goal_data["user_id"],
            title=goal_data["title"],
            description=goal_data["description"],
            target_completion_date=goal_data.get("target_completion_date"),
            priority=goal_data.get("priority", "medium"),
            category=goal_data.get("category", "general"),
            current_skill_level=goal_data.get("current_skill_level", "beginner"),
            target_skill_level=goal_data.get("target_skill_level", "intermediate"),
            motivation=goal_data.get("motivation", ""),
            status="active",
            created_at=datetime.now().isoformat()
        )
        
        success = learning_paths_service.save_learning_goal(goal)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to save learning goal")
        
        return goal.__dict__
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating learning goal: {str(e)}")

@router.get("/goals")
async def get_learning_goals(user_id: str):
    """Get learning goals for a user"""
    try:
        conn = sqlite3.connect(learning_paths_service.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM user_learning_goals 
            WHERE user_id = ? 
            ORDER BY created_at DESC
        """, (user_id,))
        
        results = cursor.fetchall()
        conn.close()
        
        goals = []
        for row in results:
            goals.append({
                'id': row[0],
                'user_id': row[1],
                'title': row[2],
                'description': row[3],
                'target_completion_date': row[4],
                'priority': row[5],
                'category': row[6],
                'current_skill_level': row[7],
                'target_skill_level': row[8],
                'motivation': row[9],
                'status': row[10],
                'created_at': row[11],
                'updated_at': row[12]
            })
        
        return goals
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching learning goals: {str(e)}")


@router.get("/user-paths")
async def get_user_learning_paths(
    authorization: str = Header(None),
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None)
):
    """
    Get all learning paths for the authenticated user
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Get user's learning paths
        learning_paths = learning_paths_service.get_user_learning_paths(user_id)
        
        # Apply filters
        if category:
            learning_paths = [lp for lp in learning_paths if lp['category'].lower() == category.lower()]
        
        if status:
            learning_paths = [lp for lp in learning_paths if lp['progress_status'] == status]
        
        return {
            "status": "success",
            "learning_paths": learning_paths,
            "total_count": len(learning_paths)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get learning paths: {str(e)}")


@router.get("/path/{path_id}")
async def get_learning_path_details(
    path_id: str,
    authorization: str = Header(None)
):
    """
    Get detailed information about a specific learning path including modules and resources
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Get learning path details
        path_details = learning_paths_service.get_learning_path_by_id(path_id)
        
        if not path_details:
            raise HTTPException(status_code=404, detail="Learning path not found")
        
        # Get user's progress for this path
        user_progress = learning_paths_service.get_user_progress(user_id, path_id)
        
        return {
            "status": "success",
            "learning_path": path_details,
            "user_progress": user_progress
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get learning path details: {str(e)}")


@router.post("/goals")
async def create_learning_goal(
    request: CreateLearningGoalRequest,
    authorization: str = Header(None)
):
    """
    Create a new learning goal for the user
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Create learning goal
        goal = UserLearningGoal(
            id=f"goal_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{user_id[:8]}",
            user_id=user_id,
            title=request.title,
            description=request.description,
            target_completion_date=request.target_completion_date,
            priority=request.priority,
            category=request.category,
            current_skill_level=request.current_skill_level,
            target_skill_level=request.target_skill_level,
            motivation=request.motivation,
            created_at=datetime.now().isoformat()
        )
        
        # Save to database
        if learning_paths_service.save_learning_goal(goal):
            return {
                "status": "success",
                "message": "Learning goal created successfully",
                "goal_id": goal.id
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to save learning goal")
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create learning goal: {str(e)}")


@router.post("/progress/update")
async def update_learning_progress(
    request: UpdateProgressRequest,
    authorization: str = Header(None)
):
    """
    Update user's progress through a learning path
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Update progress
        success = learning_paths_service.update_user_progress(
            user_id=user_id,
            learning_path_id=request.learning_path_id,
            module_id=request.module_id,
            resource_id=request.resource_id,
            time_spent_minutes=request.time_spent_minutes,
            notes=request.notes,
            completed=request.completed
        )
        
        if success:
            # Get updated progress
            updated_progress = learning_paths_service.get_user_progress(user_id, request.learning_path_id)
            
            return {
                "status": "success",
                "message": "Progress updated successfully",
                "updated_progress": updated_progress
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to update progress")
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update progress: {str(e)}")


@router.get("/resources/search")
async def search_learning_resources(
    query: str = Query(..., description="Search query for learning resources"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    difficulty: Optional[str] = Query(None, description="Filter by difficulty level"),
    authorization: str = Header(None)
):
    """
    Search for learning resources using MCP orchestrator (YouTube + Brave Search).
    Falls back to basic results if MCP servers are unavailable.
    """
    try:
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")

        # Try to use MCP orchestrator for real content
        from fastapi import Request
        from starlette.requests import Request as StarletteRequest
        import importlib

        try:
            # Access the app's MCP orchestrator
            from main import app
            mcp = getattr(app.state, "mcp", None)
            if mcp and mcp._started:
                result = await mcp.search_and_enrich(
                    query=query,
                    content_type=resource_type or "article",
                    max_results=5
                )
                resources = result.get("combined_resources", [])
                if resources:
                    # Add IDs and metadata to results
                    for i, r in enumerate(resources):
                        r["id"] = f"resource_{i+1}"
                        r["difficulty_level"] = difficulty or "intermediate"
                        r["estimated_time_minutes"] = 30 if r.get("resource_type") == "video" else 20
                        r["rating"] = 4.5
                        r["tags"] = [query.lower(), r.get("resource_type", "article")]

                    return {
                        "status": "success",
                        "query": query,
                        "resources": resources,
                        "total_results": len(resources),
                        "sources": result.get("sources", [])
                    }
        except Exception as mcp_err:
            # MCP orchestrator not available, fall through to fallback
            pass

        # Fallback: return placeholder resources
        fallback_resources = [
            {
                "id": "resource_1",
                "title": f"Complete Guide to {query}",
                "description": f"Comprehensive tutorial covering all aspects of {query}",
                "resource_type": resource_type or "article",
                "url": "",
                "difficulty_level": difficulty or "beginner",
                "estimated_time_minutes": 45,
                "rating": 4.5,
                "source": "pending_enrichment",
                "tags": [query.lower(), "tutorial", "guide"]
            },
            {
                "id": "resource_2",
                "title": f"{query} Video Tutorial",
                "description": f"Step-by-step video walkthrough of {query}",
                "resource_type": "video",
                "url": "",
                "difficulty_level": difficulty or "intermediate",
                "estimated_time_minutes": 30,
                "rating": 4.8,
                "source": "pending_enrichment",
                "tags": [query.lower(), "video", "walkthrough"]
            }
        ]

        return {
            "status": "success",
            "query": query,
            "resources": fallback_resources,
            "total_results": len(fallback_resources),
            "sources": ["fallback"]
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to search resources: {str(e)}")


@router.post("/enrich/{path_id}")
async def enrich_learning_path_resources(
    path_id: str,
    authorization: str = Header(None)
):
    """
    Enrich a learning path with real content from YouTube and Brave Search.
    Replaces placeholder resources (source='pending_enrichment') with real URLs.
    """
    try:
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")

        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")

        user_id = user_data.get("id")

        # Try to use MCP orchestrator
        try:
            from main import app
            mcp = getattr(app.state, "mcp", None)
            if mcp and mcp._started:
                result = await mcp.call_tool("meridian", "enrich_learning_path", {
                    "learning_path_id": path_id,
                    "user_id": user_id
                })

                if result and "content" in result:
                    import json as json_module
                    for item in result["content"]:
                        if item.get("type") == "text":
                            enrichment_data = json_module.loads(item["text"])
                            if enrichment_data.get("status") == "success":
                                return {
                                    "status": "success",
                                    "message": "Learning path enriched with real content",
                                    "path_id": path_id,
                                    "total_resources_added": enrichment_data.get("total_resources_added", 0),
                                    "enriched_path": enrichment_data.get("enriched_path")
                                }
        except Exception as mcp_err:
            pass

        # Fallback: return current path with a note
        path = learning_paths_service.get_learning_path_by_id(path_id)
        if not path:
            raise HTTPException(status_code=404, detail="Learning path not found")

        return {
            "status": "partial",
            "message": "MCP servers not available. Resources remain as placeholders.",
            "path_id": path_id,
            "learning_path": path
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to enrich learning path: {str(e)}")


@router.get("/dashboard-summary")
async def get_learning_dashboard_summary(
    authorization: str = Header(None)
):
    """
    Get summary data for learning paths dashboard integration
    """
    try:
        # Authenticate user
        token = extract_token_from_header(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        user_data = get_user_from_token(token)
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_id = user_data.get("id")
        
        # Get summary statistics
        learning_paths = learning_paths_service.get_user_learning_paths(user_id)
        
        # Calculate summary metrics
        total_paths = len(learning_paths)
        in_progress = len([lp for lp in learning_paths if lp['progress_status'] == 'in_progress'])
        completed = len([lp for lp in learning_paths if lp['progress_status'] == 'completed'])
        not_started = len([lp for lp in learning_paths if lp['progress_status'] == 'not_started'])
        
        # Calculate average progress
        total_progress = sum([lp['progress_percentage'] for lp in learning_paths])
        average_progress = total_progress / total_paths if total_paths > 0 else 0
        
        # Get recent activity
        recent_paths = learning_paths[:3]  # Most recent 3 paths
        
        return {
            "status": "success",
            "summary": {
                "total_learning_paths": total_paths,
                "paths_in_progress": in_progress,
                "paths_completed": completed,
                "paths_not_started": not_started,
                "average_progress_percentage": round(average_progress, 1),
                "total_estimated_hours": sum([lp['total_estimated_hours'] for lp in learning_paths])
            },
            "recent_paths": recent_paths,
            "categories": list(set([lp['category'] for lp in learning_paths]))
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dashboard summary: {str(e)}")


@router.get("/user-paths-by-id")
async def get_user_learning_paths_by_id(user_id: str = Query(...)):
    """
    Get learning paths for a specific user by user_id (for development/testing)
    This bypasses authentication and directly accepts user_id as parameter
    """
    try:
        # Get user's learning paths directly by user_id
        learning_paths = learning_paths_service.get_user_learning_paths(user_id)
        
        return {
            "status": "success",
            "learning_paths": learning_paths,
            "total_count": len(learning_paths),
            "user_id": user_id
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get learning paths for user {user_id}: {str(e)}")
