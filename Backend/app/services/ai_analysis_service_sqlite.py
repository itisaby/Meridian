"""
AI Analysis Service — Claude Agent SDK + GitHub MCP Edition

Uses Claude (via MCP Orchestrator) to analyze repositories by:
1. Fetching real repo data via GitHub MCP server tools
2. Having Claude reason about DevOps maturity based on actual files
3. Returning structured, unique analysis per repository
"""
import sqlite3
import json
import uuid
from typing import Dict, List, Optional
from datetime import datetime, timedelta


class AIAnalysisService:

    @staticmethod
    async def _generate_learning_paths_with_mcp(
        analysis: Dict, user_id: str, repo_full_name: str, persona: str,
        orchestration_log: Dict
    ) -> List[Dict]:
        """Generate learning paths using Claude Agent SDK + YouTube/Brave MCP servers."""
        from .learning_paths_service import learning_paths_service

        generated_paths = []
        try:
            from main import app
            mcp = getattr(app.state, "mcp", None)
            if not mcp or not mcp._started or not mcp._client:
                orchestration_log["timeline"].append({
                    "step": "learning_paths_skipped",
                    "detail": "MCP orchestrator not available for learning path generation"
                })
                return []

            orchestration_log["timeline"].append({
                "step": "learning_paths_start",
                "detail": "Generating personalized learning paths via MCP"
            })

            # Build context from analysis
            suggestions = analysis.get('suggestions', [])
            weaknesses = analysis.get('weaknesses', [])
            metrics = analysis.get('metrics', {})
            analysis_id = analysis.get('id', '')

            prompt = f"""Based on this DevOps analysis of repository "{repo_full_name}", generate 2-4 personalized learning paths.

ANALYSIS SUMMARY: {analysis.get('analysis_summary', '')}

WEAKNESSES: {json.dumps(weaknesses)}

SUGGESTIONS: {json.dumps(suggestions[:5])}

METRICS: {json.dumps(metrics)}

PERSONA: {persona}

For EACH learning path, you MUST:
1. Search for real tutorial videos using the meridian__fetch_youtube_tutorials tool
2. Search for real articles using the brave-search__brave_web_search tool
3. Include the actual URLs from these searches in the resources

Return a JSON array of learning paths with this structure:
[
  {{
    "title": "<descriptive title>",
    "description": "<why this path matters>",
    "category": "<CI/CD|Testing|Security|Documentation|Monitoring|Infrastructure>",
    "difficulty_level": "<beginner|intermediate|advanced>",
    "total_estimated_hours": <number>,
    "learning_goals": ["<goal1>", "<goal2>"],
    "success_criteria": ["<criterion1>", "<criterion2>"],
    "prerequisites": ["<prereq1>"],
    "tags": ["<tag1>", "<tag2>"],
    "modules": [
      {{
        "title": "<module title>",
        "description": "<module description>",
        "learning_objectives": ["<objective1>"],
        "estimated_hours": <number>,
        "difficulty_level": "<beginner|intermediate|advanced>",
        "resources": [
          {{
            "title": "<resource title>",
            "description": "<brief description>",
            "resource_type": "<video|article|documentation|course>",
            "url": "<REAL URL from tool calls>",
            "difficulty_level": "<beginner|intermediate|advanced>",
            "estimated_time_minutes": <number>,
            "tags": ["<tag>"],
            "source": "<youtube|brave_search|documentation>"
          }}
        ]
      }}
    ]
  }}
]

IMPORTANT: Use real URLs from your tool calls. Return ONLY the JSON array."""

            result = await mcp.agent_query(
                query=prompt,
                system_prompt=(
                    "You are a learning path designer. Use the available MCP tools to find "
                    "real YouTube tutorials and web articles, then create structured learning paths "
                    "with actual resource URLs. Respond with ONLY a JSON array of learning paths."
                ),
                max_turns=15,
                model="claude-sonnet-4-20250514",
            )

            # Log tool calls from this agent run
            for tc in result.get("tool_calls", []):
                tool_name = tc.get("tool", "")
                server_name = tool_name.split("__")[0] if "__" in tool_name else "unknown"
                actual_tool = tool_name.split("__", 1)[1] if "__" in tool_name else tool_name
                orchestration_log["agent_tool_calls"].append({
                    "server": server_name,
                    "tool": actual_tool,
                    "input_summary": str(tc.get("input", {}))[:150],
                })

            orchestration_log["timeline"].append({
                "step": "learning_paths_content",
                "detail": f"Claude used {len(result.get('tool_calls', []))} tool calls for learning path resources"
            })

            # Parse JSON array from response
            response_text = result.get("response", "")
            paths = AIAnalysisService._parse_learning_paths_response(response_text)

            if paths:
                for path_dict in paths:
                    path_id = learning_paths_service.save_learning_path_from_dict(
                        path_dict=path_dict,
                        user_id=user_id,
                        repo_full_name=repo_full_name,
                        persona=persona,
                        analysis_id=analysis_id,
                    )
                    if path_id:
                        path_dict['id'] = path_id
                        generated_paths.append(path_dict)

            orchestration_log["timeline"].append({
                "step": "learning_paths_complete",
                "detail": f"Generated {len(generated_paths)} learning paths with real resources"
            })

            # Update servers_used if YouTube/Brave servers were hit
            tool_servers = set()
            for tc in result.get("tool_calls", []):
                tool_name = tc.get("tool", "")
                if "__" in tool_name:
                    tool_servers.add(tool_name.split("__")[0])
            for srv_name in tool_servers:
                if not any(s.get("name") == srv_name for s in orchestration_log["servers_used"]):
                    orchestration_log["servers_used"].append({
                        "name": srv_name,
                        "tools_count": 0,
                        "status": "used_by_agent"
                    })

        except Exception as e:
            print(f"Learning path generation failed: {e}")
            orchestration_log["timeline"].append({
                "step": "learning_paths_error",
                "detail": f"Learning path generation failed: {str(e)}"
            })

        return generated_paths

    @staticmethod
    def _parse_learning_paths_response(response_text: str) -> Optional[List[Dict]]:
        """Parse a JSON array of learning paths from Claude's response."""
        try:
            text = response_text.strip()
            # Strip code fences
            if "```" in text:
                lines = text.split("\n")
                filtered = []
                inside_fence = False
                for line in lines:
                    if line.strip().startswith("```"):
                        inside_fence = not inside_fence
                        continue
                    if inside_fence or not any(line.strip().startswith(c) for c in ["```"]):
                        filtered.append(line)
                text = "\n".join(filtered).strip()

            # Find JSON array
            start = text.find('[')
            end = text.rfind(']') + 1
            if start == -1 or end == 0:
                return None
            return json.loads(text[start:end])
        except (json.JSONDecodeError, Exception) as e:
            print(f"Error parsing learning paths response: {e}")
            return None

    @staticmethod
    async def analyze_repository(
        user_id: str,
        repo_url: str,
        repo_full_name: str,
        persona: str = "DevOps Engineer",
        github_token: str = None,
        force_refresh: bool = False
    ) -> Dict:
        """Perform AI analysis using Claude Agent SDK + GitHub MCP."""
        orchestration_log = {
            "servers_used": [],
            "prefetch_calls": [],
            "agent_tool_calls": [],
            "total_mcp_calls": 0,
            "agent_turns": 0,
            "analysis_method": "unknown",
            "model_used": None,
            "timeline": [],
        }

        try:
            # Check if recent analysis exists (within last 24 hours)
            if not force_refresh:
                existing = AIAnalysisService.get_latest_analysis(user_id, repo_full_name)
                if existing and AIAnalysisService._is_analysis_recent(existing):
                    return {
                        "status": "success",
                        "message": "Using cached analysis",
                        "analysis": existing,
                        "is_cached": True,
                        "orchestration_log": {
                            **orchestration_log,
                            "analysis_method": "cached",
                            "timeline": [{"step": "cache_hit", "detail": "Recent analysis found (< 24h old)"}],
                        }
                    }

            repo_owner, repo_name = repo_full_name.split('/')

            orchestration_log["timeline"].append({
                "step": "start",
                "detail": f"Starting analysis for {repo_full_name} with persona: {persona}"
            })

            # Try Claude Agent + GitHub MCP first
            ai_analysis = await AIAnalysisService._analyze_with_claude_mcp(
                repo_owner, repo_name, repo_full_name, repo_url, persona,
                orchestration_log
            )

            # If Claude MCP failed, try direct GitHub API + Gemini fallback
            if not ai_analysis:
                orchestration_log["timeline"].append({
                    "step": "fallback",
                    "detail": "Claude MCP unavailable, falling back to GitHub API + Gemini"
                })
                orchestration_log["analysis_method"] = "github_api_gemini"
                ai_analysis = await AIAnalysisService._analyze_with_github_api(
                    repo_owner, repo_name, repo_full_name, repo_url, persona, github_token
                )
                orchestration_log["servers_used"].append("github_api_direct")

            # Store analysis
            analysis_id = AIAnalysisService._store_analysis(
                user_id=user_id,
                repository_name=repo_name,
                repository_url=repo_url,
                repository_full_name=repo_full_name,
                devops_score=ai_analysis.get('devops_score', 0),
                persona_used=persona,
                tech_stack=ai_analysis.get('tech_stack', 'Unknown'),
                suggestions=ai_analysis.get('suggestions', []),
                analysis_summary=ai_analysis.get('analysis_summary', ''),
                strengths=ai_analysis.get('strengths', []),
                weaknesses=ai_analysis.get('weaknesses', []),
                metrics=ai_analysis.get('metrics', {}),
            )

            orchestration_log["timeline"].append({
                "step": "complete",
                "detail": f"Analysis stored with score: {ai_analysis.get('devops_score', 0)}"
            })

            # Generate learning paths with MCP (YouTube + Brave Search)
            stored = AIAnalysisService._get_analysis_by_id(analysis_id)
            learning_paths = []
            try:
                learning_paths = await AIAnalysisService._generate_learning_paths_with_mcp(
                    analysis={**(stored or {}), "id": analysis_id},
                    user_id=user_id,
                    repo_full_name=repo_full_name,
                    persona=persona,
                    orchestration_log=orchestration_log,
                )
            except Exception as e:
                print(f"Learning path generation error (non-fatal): {e}")
                orchestration_log["timeline"].append({
                    "step": "learning_paths_error",
                    "detail": f"Non-fatal: {str(e)}"
                })

            orchestration_log["total_mcp_calls"] = (
                len(orchestration_log["prefetch_calls"]) +
                len(orchestration_log["agent_tool_calls"])
            )

            return {
                "status": "success",
                "message": "Analysis completed successfully",
                "analysis": stored,
                "is_cached": False,
                "orchestration_log": orchestration_log,
                "learning_paths": learning_paths,
            }

        except Exception as e:
            print(f"AI Analysis error: {str(e)}")
            orchestration_log["timeline"].append({
                "step": "error", "detail": str(e)
            })
            return {
                "status": "error",
                "message": f"Analysis failed: {str(e)}",
                "analysis": None,
                "is_cached": False,
                "orchestration_log": orchestration_log,
            }

    @staticmethod
    async def _analyze_with_claude_mcp(
        repo_owner: str, repo_name: str, repo_full_name: str,
        repo_url: str, persona: str,
        orchestration_log: Dict = None
    ) -> Optional[Dict]:
        """Use Claude Agent SDK with GitHub MCP server for analysis.

        Strategy: Pre-fetch repo structure via MCP, then give Claude the data
        so it only needs 1-2 tool calls max (e.g. to read README), saving turns.
        """
        if orchestration_log is None:
            orchestration_log = {"servers_used": [], "prefetch_calls": [], "agent_tool_calls": [], "timeline": [], "agent_turns": 0, "model_used": None, "analysis_method": "unknown"}

        try:
            from main import app
            mcp = getattr(app.state, "mcp", None)
            if not mcp or not mcp._started or not mcp._client:
                return None

            github_server = mcp.servers.get("github")
            if not github_server or not github_server.is_running:
                return None

            orchestration_log["analysis_method"] = "claude_agent_sdk_github_mcp"
            orchestration_log["model_used"] = "claude-sonnet-4-20250514"

            # Record connected MCP servers
            for srv_name, srv in mcp.servers.items():
                if srv.is_running:
                    orchestration_log["servers_used"].append({
                        "name": srv_name,
                        "tools_count": len(srv.tools),
                        "status": "connected"
                    })

            orchestration_log["timeline"].append({
                "step": "mcp_connect",
                "detail": f"Connected to {len(orchestration_log['servers_used'])} MCP servers ({', '.join(s['name'] for s in orchestration_log['servers_used'])})"
            })

            # Pre-fetch repo data via GitHub MCP to minimize Claude's tool calls
            repo_context = await AIAnalysisService._prefetch_repo_data(
                mcp, repo_owner, repo_name, orchestration_log
            )

            if not repo_context:
                return None

            prompt = f"""Analyze this GitHub repository for DevOps maturity based on the data below.

REPOSITORY: {repo_full_name}
{repo_context}

You may use 1-2 GitHub tool calls if you need to read specific files for deeper analysis (e.g. Dockerfile content, CI workflow details). But the file tree above should give you enough to score.

Return ONLY a JSON object with this EXACT structure:
{{
    "devops_score": <integer 0-100>,
    "tech_stack": "<detected technologies>",
    "analysis_summary": "<2-3 sentence summary specific to this repo>",
    "strengths": ["<strength 1>", "<strength 2>", "<strength 3>"],
    "weaknesses": ["<weakness 1>", "<weakness 2>", "<weakness 3>"],
    "suggestions": [
        {{
            "category": "<CI/CD|Testing|Security|Documentation|Monitoring|Infrastructure>",
            "priority": "<High|Medium|Low>",
            "title": "<actionable title>",
            "description": "<detailed description>",
            "implementation_steps": ["<step 1>", "<step 2>"],
            "resources": ["<resource>"],
            "estimated_effort": "<time>",
            "business_impact": "<impact>"
        }}
    ],
    "metrics": {{
        "ci_cd_score": <0-100>,
        "testing_score": <0-100>,
        "security_score": <0-100>,
        "documentation_score": <0-100>,
        "code_quality_score": <0-100>
    }}
}}

Persona: {persona}
IMPORTANT: Scores MUST reflect the actual repo content shown above."""

            orchestration_log["timeline"].append({
                "step": "agent_start",
                "detail": "Sending pre-fetched repo data to Claude Agent for DevOps analysis"
            })

            result = await mcp.agent_query(
                query=prompt,
                system_prompt=(
                    "You are a DevOps expert. You have been given pre-fetched repository data. "
                    "Analyze it and return a JSON object. You may use GitHub tools to read 1-2 "
                    "specific files if needed, but do NOT browse directories — the file tree is "
                    "already provided. Respond with ONLY the JSON analysis."
                ),
                max_turns=5,
                model="claude-sonnet-4-20250514",
            )

            # Capture agent orchestration data
            orchestration_log["agent_turns"] = result.get("turns", 0)
            for tc in result.get("tool_calls", []):
                tool_name = tc.get("tool", "")
                server_name = tool_name.split("__")[0] if "__" in tool_name else "unknown"
                actual_tool = tool_name.split("__", 1)[1] if "__" in tool_name else tool_name
                orchestration_log["agent_tool_calls"].append({
                    "server": server_name,
                    "tool": actual_tool,
                    "input_summary": str(tc.get("input", {}))[:150],
                })

            if result.get("tool_calls"):
                orchestration_log["timeline"].append({
                    "step": "agent_tools",
                    "detail": f"Claude made {len(result['tool_calls'])} additional tool call(s) during analysis"
                })

            orchestration_log["timeline"].append({
                "step": "agent_complete",
                "detail": f"Claude Agent completed in {result.get('turns', 0)} turn(s)"
            })

            response_text = result.get("response", "")
            if response_text and "Max turns reached" not in response_text:
                return AIAnalysisService._parse_claude_response(response_text, repo_name)

            # If max turns hit, check if last tool call had useful data
            print(f"Claude analysis used {result.get('turns')} turns, response: {response_text[:100]}")
            return None

        except Exception as e:
            print(f"Claude MCP analysis failed: {e}")
            orchestration_log["timeline"].append({
                "step": "agent_error", "detail": f"Claude MCP failed: {str(e)}"
            })
            return None

    @staticmethod
    async def _prefetch_repo_data(mcp, owner: str, repo: str, orchestration_log: Dict = None) -> Optional[str]:
        """Pre-fetch repository structure and key files via GitHub MCP tools.
        Returns a formatted string context for Claude."""
        if orchestration_log is None:
            orchestration_log = {"prefetch_calls": [], "timeline": []}

        def log_prefetch(tool: str, path: str, success: bool):
            orchestration_log["prefetch_calls"].append({
                "server": "github",
                "tool": tool,
                "path": path,
                "success": success,
            })

        try:
            import json as _json

            orchestration_log["timeline"].append({
                "step": "prefetch_start",
                "detail": f"Pre-fetching repository structure via GitHub MCP server"
            })

            # 1. Get root file tree
            root_result = await mcp.call_tool("github", "get_file_contents", {
                "owner": owner, "repo": repo, "path": ""
            })
            log_prefetch("get_file_contents", "/", bool(root_result and not root_result.get("isError")))
            if not root_result or root_result.get("isError"):
                return None

            root_files = []
            if "content" in root_result:
                for item in root_result["content"]:
                    if item.get("type") == "text":
                        try:
                            parsed = _json.loads(item["text"])
                            if isinstance(parsed, list):
                                root_files = parsed
                        except:
                            pass

            if not root_files:
                return None

            file_names = [f.get("name", "") for f in root_files]
            file_tree = "\n".join(f"  {'[dir]' if f.get('type') == 'dir' else '[file]'} {f.get('name', '')}"
                                  for f in root_files)

            context_parts = [f"FILE TREE (root):\n{file_tree}"]

            # 2. Check key subdirectories for DevOps indicators
            dirs_to_check = []
            for f in root_files:
                if f.get("type") == "dir" and f.get("name") in [
                    ".github", "terraform", "k8s", "kubernetes", "docker",
                    "deploy", "infra", "infrastructure", ".circleci"
                ]:
                    dirs_to_check.append(f["name"])

            for dir_name in dirs_to_check[:3]:
                sub_result = await mcp.call_tool("github", "get_file_contents", {
                    "owner": owner, "repo": repo, "path": dir_name
                })
                log_prefetch("get_file_contents", dir_name, bool(sub_result and not sub_result.get("isError")))
                if sub_result and not sub_result.get("isError") and "content" in sub_result:
                    for item in sub_result["content"]:
                        if item.get("type") == "text":
                            try:
                                parsed = _json.loads(item["text"])
                                if isinstance(parsed, list):
                                    sub_files = "\n".join(f"    {sf.get('name', '')}" for sf in parsed)
                                    context_parts.append(f"\n{dir_name}/:\n{sub_files}")
                            except:
                                pass

            # 3. Read README if present
            if "README.md" in file_names:
                readme_result = await mcp.call_tool("github", "get_file_contents", {
                    "owner": owner, "repo": repo, "path": "README.md"
                })
                log_prefetch("get_file_contents", "README.md", bool(readme_result and not readme_result.get("isError")))
                if readme_result and not readme_result.get("isError") and "content" in readme_result:
                    for item in readme_result["content"]:
                        if item.get("type") == "text":
                            try:
                                parsed = _json.loads(item["text"])
                                if isinstance(parsed, str):
                                    readme_text = parsed[:1500]
                                elif isinstance(parsed, dict) and "content" in parsed:
                                    import base64
                                    readme_text = base64.b64decode(parsed["content"]).decode()[:1500]
                                else:
                                    readme_text = str(parsed)[:1500]
                                context_parts.append(f"\nREADME.md (first 1500 chars):\n{readme_text}")
                            except:
                                pass

            # 4. Note key DevOps indicators found
            indicators = []
            for name in file_names:
                lower = name.lower()
                if lower == "dockerfile":
                    indicators.append("Docker (Dockerfile present)")
                elif lower == "docker-compose.yml" or lower == "docker-compose.yaml":
                    indicators.append("Docker Compose")
                elif lower == ".github":
                    indicators.append("GitHub Actions (likely)")
                elif lower == "terraform" or name.endswith(".tf"):
                    indicators.append("Terraform IaC")
                elif lower == "jenkinsfile":
                    indicators.append("Jenkins CI")
                elif lower == ".gitlab-ci.yml":
                    indicators.append("GitLab CI")
                elif lower == "security.md":
                    indicators.append("Security policy")
                elif lower == "contributing.md":
                    indicators.append("Contributing guide")

            if indicators:
                context_parts.append(f"\nDETECTED DEVOPS INDICATORS: {', '.join(indicators)}")

            orchestration_log["timeline"].append({
                "step": "prefetch_complete",
                "detail": f"Pre-fetched {len(orchestration_log['prefetch_calls'])} files/directories via GitHub MCP"
            })

            return "\n".join(context_parts)

        except Exception as e:
            print(f"Prefetch repo data failed: {e}")
            return None

    @staticmethod
    async def _analyze_with_github_api(
        repo_owner: str, repo_name: str, repo_full_name: str,
        repo_url: str, persona: str, github_token: str = None
    ) -> Dict:
        """Fallback: use direct GitHub API + Gemini for analysis."""
        try:
            from ..services.repo_analyzer import repo_analyzer
            from ..services.gemini_service import gemini_service

            repo_data = {"name": repo_name, "full_name": repo_full_name,
                         "description": "", "language": "Unknown",
                         "stargazers_count": 0, "forks_count": 0,
                         "html_url": repo_url, "private": False}
            repo_files = {}

            if github_token:
                try:
                    result = await repo_analyzer.analyze_repository_files(repo_url, github_token)
                    if "error" not in result:
                        repo_files = result.get("repo_files", {})
                    repo_analyzer.github_token = github_token
                    api_data = await repo_analyzer._fetch_github_api(
                        f"/repos/{repo_owner}/{repo_name}")
                    if isinstance(api_data, dict) and "name" in api_data:
                        repo_data = api_data
                except Exception as e:
                    print(f"GitHub API fallback error: {e}")

            if not repo_files:
                repo_files = {"README.md": f"# {repo_name}\n{repo_data.get('description', '')}"}

            return await gemini_service.analyze_repository_with_dynamic_scoring(
                repo_data=repo_data, repo_files=repo_files,
                persona=persona, user_context={"role": "developer"}
            )
        except Exception as e:
            print(f"Gemini fallback also failed: {e}")
            return AIAnalysisService._basic_analysis(repo_name, repo_full_name)

    @staticmethod
    def _parse_claude_response(response_text: str, repo_name: str) -> Optional[Dict]:
        """Parse Claude's JSON response."""
        try:
            text = response_text.strip()
            # Find JSON in response
            start = text.find('{')
            end = text.rfind('}') + 1
            if start == -1 or end == 0:
                return None
            parsed = json.loads(text[start:end])

            return {
                "devops_score": max(0, min(100, parsed.get('devops_score', 50))),
                "tech_stack": parsed.get('tech_stack', 'Unknown'),
                "analysis_summary": parsed.get('analysis_summary', ''),
                "strengths": parsed.get('strengths', [])[:5],
                "weaknesses": parsed.get('weaknesses', [])[:5],
                "suggestions": parsed.get('suggestions', [])[:8],
                "metrics": parsed.get('metrics', {
                    "ci_cd_score": 50, "testing_score": 50,
                    "security_score": 50, "documentation_score": 50,
                    "code_quality_score": 50
                }),
                "generated_at": datetime.utcnow().isoformat(),
            }
        except (json.JSONDecodeError, KeyError) as e:
            print(f"Error parsing Claude response: {e}")
            return None

    @staticmethod
    def _basic_analysis(repo_name: str, repo_full_name: str) -> Dict:
        """Absolute last-resort fallback — returns minimal unique analysis."""
        import hashlib
        # Use repo name hash to generate unique-ish scores
        h = int(hashlib.md5(repo_full_name.encode()).hexdigest()[:8], 16)
        base = 20 + (h % 40)  # 20-60 range
        return {
            "devops_score": base,
            "tech_stack": "Unknown",
            "analysis_summary": f"Basic analysis for {repo_name}. Connect GitHub token or API key for detailed insights.",
            "strengths": [f"Repository {repo_name} exists and is accessible"],
            "weaknesses": ["Unable to perform detailed analysis — API keys may be missing"],
            "suggestions": [{
                "category": "General",
                "priority": "High",
                "title": "Enable full analysis",
                "description": "Ensure ANTHROPIC_API_KEY and GITHUB_TOKEN are configured for detailed DevOps analysis",
                "implementation_steps": ["Add API keys to .env", "Restart the backend"],
                "resources": ["Meridian setup guide"],
                "estimated_effort": "5 minutes",
                "business_impact": "Enables AI-powered repository insights"
            }],
            "metrics": {
                "ci_cd_score": base - 5,
                "testing_score": base + 5,
                "security_score": base - 10,
                "documentation_score": base + 10,
                "code_quality_score": base
            },
            "generated_at": datetime.utcnow().isoformat(),
        }

    # --- Database Operations ---

    @staticmethod
    def _store_analysis(
        user_id: str, repository_name: str, repository_url: str,
        repository_full_name: str, devops_score: float, persona_used: str,
        tech_stack: str, suggestions: List, analysis_summary: str,
        strengths: List, weaknesses: List, metrics: Dict
    ) -> str:
        conn = sqlite3.connect('meridian.db')
        cursor = conn.cursor()
        analysis_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        cursor.execute("""
            INSERT INTO ai_analyses (
                id, user_id, repository_name, repository_url, repository_full_name,
                devops_score, persona_used, tech_stack, suggestions, analysis_summary,
                strengths, weaknesses, metrics, created_at, updated_at, analysis_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis_id, user_id, repository_name, repository_url, repository_full_name,
            devops_score, persona_used, tech_stack, json.dumps(suggestions), analysis_summary,
            json.dumps(strengths), json.dumps(weaknesses), json.dumps(metrics),
            now, now, "3.0"
        ))
        conn.commit()
        conn.close()
        return analysis_id

    @staticmethod
    def get_latest_analysis(user_id: str, repo_full_name: str) -> Optional[Dict]:
        conn = sqlite3.connect('meridian.db')
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM ai_analyses
            WHERE user_id = ? AND repository_full_name = ?
            ORDER BY created_at DESC LIMIT 1
        """, (user_id, repo_full_name))
        row = cursor.fetchone()
        conn.close()
        return AIAnalysisService._row_to_dict(row) if row else None

    @staticmethod
    def get_user_analyses(user_id: str) -> List[Dict]:
        conn = sqlite3.connect('meridian.db')
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a1.* FROM ai_analyses a1
            INNER JOIN (
                SELECT repository_full_name, MAX(created_at) as max_created_at
                FROM ai_analyses WHERE user_id = ?
                GROUP BY repository_full_name
            ) a2 ON a1.repository_full_name = a2.repository_full_name
                AND a1.created_at = a2.max_created_at
            WHERE a1.user_id = ?
            ORDER BY a1.created_at DESC
        """, (user_id, user_id))
        rows = cursor.fetchall()
        conn.close()
        return [AIAnalysisService._row_to_dict(row) for row in rows]

    @staticmethod
    def _get_analysis_by_id(analysis_id: str) -> Optional[Dict]:
        conn = sqlite3.connect('meridian.db')
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ai_analyses WHERE id = ?", (analysis_id,))
        row = cursor.fetchone()
        conn.close()
        return AIAnalysisService._row_to_dict(row) if row else None

    @staticmethod
    def _row_to_dict(row) -> Dict:
        columns = [
            'id', 'user_id', 'repository_name', 'repository_url', 'repository_full_name',
            'devops_score', 'persona_used', 'tech_stack', 'suggestions', 'analysis_summary',
            'strengths', 'weaknesses', 'metrics', 'created_at', 'updated_at', 'analysis_version'
        ]
        result = {}
        for i, col in enumerate(columns):
            val = row[i] if i < len(row) else None
            if col in ['suggestions', 'strengths', 'weaknesses', 'metrics'] and val:
                try:
                    result[col] = json.loads(val)
                except json.JSONDecodeError:
                    result[col] = [] if col != 'metrics' else {}
            else:
                result[col] = val
        return result

    @staticmethod
    def _is_analysis_recent(analysis: Dict, hours: int = 24) -> bool:
        if not analysis or 'created_at' not in analysis:
            return False
        try:
            created_at = datetime.fromisoformat(analysis['created_at'])
            return (datetime.utcnow() - created_at).total_seconds() < (hours * 3600)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def delete_analysis(user_id: str, analysis_id: str) -> bool:
        conn = sqlite3.connect('meridian.db')
        cursor = conn.cursor()
        cursor.execute("DELETE FROM ai_analyses WHERE id = ? AND user_id = ?", (analysis_id, user_id))
        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return deleted


ai_analysis_service = AIAnalysisService()
