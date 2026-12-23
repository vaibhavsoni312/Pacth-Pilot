
import base64
import json

from urllib.parse import urlparse, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from fastapi import FastAPI, HTTPException

from app.schemas import RepositoryRequest, RepositoryFileRequest


app = FastAPI(title="PatchPilot API")


# Helper function to communicate with GitHub API
def github_get(api_url):
    request = Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "PatchPilot"
        }
    )

    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        if error.code == 404:
            raise HTTPException(
                status_code=404,
                detail="GitHub repository not found or is private."
            )

        if error.code == 403:
            raise HTTPException(
                status_code=403,
                detail="GitHub API rate limit exceeded or access denied."
            )

        raise HTTPException(
            status_code=error.code,
            detail="GitHub API request failed."
        )

    except URLError:
        raise HTTPException(
            status_code=503,
            detail="Could not connect to GitHub."
        )


# Helper function to extract owner and repository
def get_repository_details(repo_url):
    parsed_url = urlparse(str(repo_url))

    if parsed_url.hostname not in ["github.com", "www.github.com"]:
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid GitHub repository URL."
        )

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub repository URL."
        )

    owner = parts[0]
    repository = parts[1].removesuffix(".git")

    return owner, repository


# Home endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to PatchPilot!",
        "status": "Backend is running"
    }


# Health check endpoint
@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Receive repository URL
@app.post("/repository")
def add_repository(repo: RepositoryRequest):
    return {
        "message": "Repository received successfully!",
        "repository_url": str(repo.repo_url)
    }


# Endpoint 1: Fetch repository information
@app.post("/repository/analyze")
def analyze_repository(repo: RepositoryRequest):

    owner, repository = get_repository_details(repo.repo_url)

    api_url = (
        f"https://api.github.com/repos/{owner}/{repository}"
    )

    data = github_get(api_url)

    return {
        "message": "Repository fetched successfully!",
        "owner": data["owner"]["login"],
        "repository": data["name"],
        "description": data["description"],
        "default_branch": data["default_branch"],
        "stars": data["stargazers_count"],
        "status": "Repository information retrieved"
    }


# Endpoint 2: Fetch repository file structure
@app.post("/repository/files")
def get_repository_files(repo: RepositoryRequest):

    owner, repository = get_repository_details(repo.repo_url)

    repo_api_url = (
        f"https://api.github.com/repos/{owner}/{repository}"
    )

    repo_data = github_get(repo_api_url)

    default_branch = repo_data["default_branch"]

    branch = quote(default_branch, safe="")

    tree_api_url = (
        f"https://api.github.com/repos/{owner}/{repository}"
        f"/git/trees/{branch}?recursive=1"
    )

    tree_data = github_get(tree_api_url)

    files = []

    for item in tree_data.get("tree", []):
        files.append({
            "path": item["path"],
            "type": item["type"]
        })

    return {
        "message": "Repository file structure fetched successfully!",
        "owner": owner,
        "repository": repository,
        "default_branch": default_branch,
        "total_items": len(files),
        "truncated": tree_data.get("truncated", False),
        "files": files
    }


# Endpoint 3: Fetch actual file content
@app.post("/repository/file")
def get_repository_file(repo: RepositoryFileRequest):

    owner, repository = get_repository_details(repo.repo_url)

    file_path = quote(repo.file_path.strip("/"), safe="/")

    if not file_path:
        raise HTTPException(
            status_code=400,
            detail="File path cannot be empty."
        )

    api_url = (
        f"https://api.github.com/repos/{owner}/{repository}"
        f"/contents/{file_path}"
    )

    request = Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "PatchPilot"
        }
    )

    try:
        with urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        if error.code == 404:
            raise HTTPException(
                status_code=404,
                detail="File not found or repository is private."
            )

        if error.code == 403:
            raise HTTPException(
                status_code=403,
                detail="GitHub API rate limit exceeded or access denied."
            )

        raise HTTPException(
            status_code=error.code,
            detail="GitHub API request failed."
        )

    except URLError:
        raise HTTPException(
            status_code=503,
            detail="Could not connect to GitHub."
        )

    if data.get("type") != "file":
        raise HTTPException(
            status_code=400,
            detail="The requested path is not a file."
        )

    try:
        content = base64.b64decode(data["content"]).decode("utf-8")

    except (KeyError, ValueError, UnicodeDecodeError):
        raise HTTPException(
            status_code=415,
            detail="File content could not be decoded as UTF-8."
        )

    return {
        "message": "File fetched successfully!",
        "owner": owner,
        "repository": repository,
        "file_path": repo.file_path,
        "content": content
    }