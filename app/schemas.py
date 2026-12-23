
from pydantic import BaseModel, HttpUrl


class RepositoryRequest(BaseModel):
    repo_url: HttpUrl


class RepositoryFileRequest(BaseModel):
    repo_url: HttpUrl
    file_path: str
