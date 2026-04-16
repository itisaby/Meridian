from pydantic import BaseModel
from typing import List, Optional


class User(BaseModel):
    name: str
    email: str
    role: str  # student, professional, manager
    skills: Optional[List[str]] = []


class UserLogin(BaseModel):
    email: str
    password: str


class UserSignup(BaseModel):
    name: str
    email: str
    password: str
    role: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    skills: List[str]
    created_at: str


class AuthResponse(BaseModel):
    user: UserResponse
    token: str


class GitHubAuth(BaseModel):
    githubId: int
    username: str
    name: str
    email: Optional[str] = None
    avatarUrl: Optional[str] = None
    bio: Optional[str] = None
    location: Optional[str] = None
    company: Optional[str] = None
    blog: Optional[str] = None
    publicRepos: Optional[int] = None
    followers: Optional[int] = None
    following: Optional[int] = None
    accessToken: Optional[str] = None


class RoleUpdate(BaseModel):
    role: str


class Repository(BaseModel):
    repo_url: str
    user_id: str


class RepositoryResponse(BaseModel):
    id: str
    user_id: str
    repo_url: str
    repo_name: str
    analysis_data: Optional[str] = None
    created_at: str


class AnalysisRequest(BaseModel):
    repo_id: str
    persona: str
    user_id: str


class CollaborationSession(BaseModel):
    repo_id: str
    user_ids: List[str]
