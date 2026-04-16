"""
Content Fetching MCP Tools
Provides real content fetching capabilities for learning resources:
- YouTube tutorial discovery (no API key needed)
- Web article search via Brave Search MCP
- Learning path enrichment with real resources
"""
import asyncio
import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import httpx

from brave_search_client import BraveSearchMCPClient

logger = logging.getLogger("meridian-mcp.content-tools")

# Shared Brave Search client instance
_brave_client: Optional[BraveSearchMCPClient] = None


async def get_brave_client() -> BraveSearchMCPClient:
    """Get or create the shared Brave Search MCP client."""
    global _brave_client
    if _brave_client is None:
        _brave_client = BraveSearchMCPClient()
        await _brave_client.start()
    return _brave_client


async def shutdown_brave_client():
    """Shutdown the shared Brave Search client."""
    global _brave_client
    if _brave_client:
        await _brave_client.stop()
        _brave_client = None


async def fetch_youtube_tutorials(
    topic: str,
    max_results: int = 5,
) -> List[Dict[str, Any]]:
    """
    Fetch YouTube tutorial videos for a given topic.
    Scrapes YouTube search results using httpx with browser User-Agent.
    No API key required.

    Args:
        topic: The topic to search for tutorials
        max_results: Maximum number of results to return (default 5)

    Returns:
        List of LearningResource-compatible dicts with real YouTube URLs
    """
    resources = []
    search_query = quote_plus(f"{topic} tutorial")
    url = f"https://www.youtube.com/results?search_query={search_query}"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            response = await client.get(url, headers=headers, timeout=15.0)
            html = response.text

            # Extract video data from YouTube's initial data JSON
            # YouTube embeds video data in a ytInitialData script tag
            pattern = r'var ytInitialData = ({.*?});</script>'
            match = re.search(pattern, html, re.DOTALL)

            if not match:
                # Fallback: try alternate pattern
                pattern = r'ytInitialData\s*=\s*({.*?});\s*</script>'
                match = re.search(pattern, html, re.DOTALL)

            if match:
                try:
                    data = json.loads(match.group(1))
                    contents = (
                        data.get("contents", {})
                        .get("twoColumnSearchResultsRenderer", {})
                        .get("primaryContents", {})
                        .get("sectionListRenderer", {})
                        .get("contents", [])
                    )

                    for section in contents:
                        items = (
                            section.get("itemSectionRenderer", {})
                            .get("contents", [])
                        )
                        for item in items:
                            video = item.get("videoRenderer")
                            if not video:
                                continue

                            video_id = video.get("videoId", "")
                            title = ""
                            title_runs = video.get("title", {}).get("runs", [])
                            if title_runs:
                                title = title_runs[0].get("text", "")

                            channel = ""
                            channel_runs = (
                                video.get("ownerText", {}).get("runs", [])
                            )
                            if channel_runs:
                                channel = channel_runs[0].get("text", "")

                            # Parse duration
                            duration_text = (
                                video.get("lengthText", {})
                                .get("simpleText", "0:00")
                            )
                            duration_minutes = _parse_duration(duration_text)

                            # Parse view count for rating approximation
                            view_text = (
                                video.get("viewCountText", {})
                                .get("simpleText", "0 views")
                            )

                            if video_id and title:
                                resources.append({
                                    "id": str(uuid.uuid4()),
                                    "title": title,
                                    "description": f"YouTube tutorial by {channel}",
                                    "resource_type": "video",
                                    "url": f"https://www.youtube.com/watch?v={video_id}",
                                    "difficulty_level": _estimate_difficulty(title),
                                    "estimated_time_minutes": duration_minutes,
                                    "tags": [topic.lower(), "tutorial", "youtube"],
                                    "source": "youtube",
                                    "rating": _estimate_rating_from_views(view_text),
                                    "completion_rate": 0.0,
                                    "channel": channel,
                                    "video_id": video_id,
                                })

                            if len(resources) >= max_results:
                                break

                        if len(resources) >= max_results:
                            break

                except json.JSONDecodeError:
                    logger.warning("Failed to parse YouTube initial data JSON")

            # Fallback: regex-based extraction from HTML
            if not resources:
                video_pattern = r'/watch\?v=([a-zA-Z0-9_-]{11})'
                video_ids = list(dict.fromkeys(re.findall(video_pattern, html)))

                title_pattern = r'"title":\s*{"runs":\s*\[{"text":\s*"([^"]+)"'
                titles = re.findall(title_pattern, html)

                for i, vid in enumerate(video_ids[:max_results]):
                    title = titles[i] if i < len(titles) else f"{topic} Tutorial #{i+1}"
                    resources.append({
                        "id": str(uuid.uuid4()),
                        "title": title,
                        "description": f"YouTube tutorial about {topic}",
                        "resource_type": "video",
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "difficulty_level": "intermediate",
                        "estimated_time_minutes": 15,
                        "tags": [topic.lower(), "tutorial", "youtube"],
                        "source": "youtube",
                        "rating": 4.0,
                        "completion_rate": 0.0,
                        "video_id": vid,
                    })

    except httpx.TimeoutException:
        logger.error("Timeout fetching YouTube results")
    except Exception as e:
        logger.error(f"Error fetching YouTube tutorials: {e}")

    return resources


async def search_learning_content(
    query: str,
    content_type: str = "video",
    difficulty_level: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Search for learning content across multiple sources.

    Args:
        query: Search query for learning content
        content_type: Type of content - 'video', 'article', or 'documentation'
        difficulty_level: Optional filter - 'beginner', 'intermediate', 'advanced'

    Returns:
        List of structured resources matching LearningResource schema
    """
    resources = []

    if content_type == "video":
        resources = await fetch_youtube_tutorials(query, max_results=5)
    elif content_type in ("article", "documentation"):
        # Use Brave Search for articles and documentation
        brave = await get_brave_client()
        search_query = f"{query} {content_type} tutorial guide"
        if difficulty_level:
            search_query += f" {difficulty_level}"

        results = await brave.search(search_query, count=5)

        for result in results:
            title = result.get("title", "")
            url = result.get("url", "")
            description = result.get("description", result.get("snippet", ""))

            if title and url:
                resources.append({
                    "id": str(uuid.uuid4()),
                    "title": title,
                    "description": description,
                    "resource_type": content_type,
                    "url": url,
                    "difficulty_level": difficulty_level or _estimate_difficulty(title),
                    "estimated_time_minutes": 20,
                    "tags": [query.lower(), content_type],
                    "source": "brave_search",
                    "rating": 4.0,
                    "completion_rate": 0.0,
                })
    else:
        # Mixed search: get both videos and articles
        video_task = fetch_youtube_tutorials(query, max_results=3)
        brave = await get_brave_client()
        article_results = await brave.search(f"{query} tutorial guide", count=3)

        videos = await video_task
        resources.extend(videos)

        for result in article_results:
            title = result.get("title", "")
            url = result.get("url", "")
            description = result.get("description", result.get("snippet", ""))
            if title and url:
                resources.append({
                    "id": str(uuid.uuid4()),
                    "title": title,
                    "description": description,
                    "resource_type": "article",
                    "url": url,
                    "difficulty_level": difficulty_level or _estimate_difficulty(title),
                    "estimated_time_minutes": 20,
                    "tags": [query.lower(), "article"],
                    "source": "brave_search",
                    "rating": 4.0,
                    "completion_rate": 0.0,
                })

    # Filter by difficulty if specified
    if difficulty_level:
        resources = [
            r for r in resources
            if r.get("difficulty_level") == difficulty_level
        ] or resources  # fallback to all if filter empties the list

    return resources


async def enrich_learning_path(
    learning_path_id: str,
    user_id: str,
    backend_url: str = "http://localhost:8000",
) -> Dict[str, Any]:
    """
    Enrich a learning path with real content from YouTube and web search.

    Args:
        learning_path_id: ID of the learning path to enrich
        user_id: User ID for authentication
        backend_url: Backend API base URL

    Returns:
        Enriched learning path data with real resources
    """
    try:
        # Fetch the learning path from backend
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{backend_url}/learning-paths/user-paths-by-id",
                params={"user_id": user_id},
                timeout=10.0,
            )

        if response.status_code != 200:
            return {"error": f"Failed to fetch learning paths: {response.status_code}"}

        data = response.json()
        learning_paths = data.get("learning_paths", [])

        # Find the specific learning path
        target_path = None
        for path in learning_paths:
            if path.get("id") == learning_path_id:
                target_path = path
                break

        if not target_path:
            return {"error": f"Learning path {learning_path_id} not found"}

        # Enrich each module with real resources
        enriched_modules = []
        for module in target_path.get("modules", []):
            module_title = module.get("title", "")
            category = target_path.get("category", "DevOps")

            # Search for video resources
            search_topic = f"{module_title} {category}"
            videos = await fetch_youtube_tutorials(search_topic, max_results=2)

            # Search for article resources
            articles = await search_learning_content(
                search_topic, content_type="article"
            )

            # Merge real resources with any existing ones
            existing_resources = module.get("resources", [])
            real_resources = videos + articles[:2]

            # Replace placeholder resources, keep any non-placeholder ones
            enriched_resources = [
                r for r in existing_resources
                if r.get("source") != "pending_enrichment"
                and r.get("url", "") != "https://example.com"
            ]
            enriched_resources.extend(real_resources)

            module["resources"] = enriched_resources
            enriched_modules.append(module)

        target_path["modules"] = enriched_modules

        return {
            "status": "success",
            "learning_path_id": learning_path_id,
            "enriched_path": target_path,
            "total_resources_added": sum(
                len(m.get("resources", [])) for m in enriched_modules
            ),
        }

    except Exception as e:
        logger.error(f"Error enriching learning path: {e}")
        return {"error": str(e)}


# --- Helper functions ---

def _parse_duration(duration_text: str) -> int:
    """Parse YouTube duration text like '10:30' or '1:30:00' to minutes."""
    try:
        parts = duration_text.split(":")
        if len(parts) == 3:
            return int(parts[0]) * 60 + int(parts[1]) + (1 if int(parts[2]) > 0 else 0)
        elif len(parts) == 2:
            return int(parts[0]) + (1 if int(parts[1]) > 0 else 0)
        return 10  # default
    except (ValueError, IndexError):
        return 10


def _estimate_difficulty(title: str) -> str:
    """Estimate difficulty level from title keywords."""
    title_lower = title.lower()
    if any(kw in title_lower for kw in ["beginner", "intro", "getting started", "basics", "101", "for beginners"]):
        return "beginner"
    if any(kw in title_lower for kw in ["advanced", "expert", "deep dive", "mastering", "pro"]):
        return "advanced"
    return "intermediate"


def _estimate_rating_from_views(view_text: str) -> float:
    """Estimate a rating based on view count text."""
    try:
        view_text = view_text.lower().replace(",", "").replace(" views", "")
        if "k" in view_text:
            views = float(view_text.replace("k", "")) * 1000
        elif "m" in view_text:
            views = float(view_text.replace("m", "")) * 1_000_000
        else:
            views = float(view_text)

        if views > 1_000_000:
            return 4.8
        elif views > 100_000:
            return 4.5
        elif views > 10_000:
            return 4.2
        else:
            return 4.0
    except (ValueError, AttributeError):
        return 4.0
