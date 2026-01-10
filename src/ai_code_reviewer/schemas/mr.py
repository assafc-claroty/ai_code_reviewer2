"""Merge Request / Pull Request schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Author(BaseModel):
    """MR/PR author information."""

    model_config = ConfigDict(strict=True)

    id: int = Field(description="User ID")
    username: str = Field(description="Username")
    name: str = Field(description="Display name")
    email: str | None = Field(default=None, description="Email address")


class Commit(BaseModel):
    """Commit information."""

    model_config = ConfigDict(strict=True)

    id: str = Field(min_length=7, max_length=40, description="Commit SHA")
    short_id: str = Field(min_length=7, max_length=12, description="Short SHA")
    title: str = Field(description="Commit title/message")
    author_name: str = Field(description="Author name")
    author_email: str = Field(description="Author email")
    created_at: datetime = Field(description="Commit timestamp")


class DiffPosition(BaseModel):
    """Position information for inline comments in GitLab."""

    model_config = ConfigDict(strict=True)

    base_sha: str = Field(description="Base commit SHA")
    start_sha: str = Field(description="Start commit SHA")
    head_sha: str = Field(description="Head commit SHA")
    old_path: str = Field(description="Old file path")
    new_path: str = Field(description="New file path")
    position_type: str = Field(default="text", description="Position type")
    old_line: int | None = Field(default=None, description="Line in old file")
    new_line: int | None = Field(default=None, description="Line in new file")


class ChangedFile(BaseModel):
    """A file changed in the MR."""

    model_config = ConfigDict(strict=True)

    old_path: str = Field(description="Old file path")
    new_path: str = Field(description="New file path")
    a_mode: str = Field(default="100644", description="Old file mode")
    b_mode: str = Field(default="100644", description="New file mode")
    new_file: bool = Field(default=False, description="Is this a new file")
    renamed_file: bool = Field(default=False, description="Was the file renamed")
    deleted_file: bool = Field(default=False, description="Was the file deleted")
    diff: str = Field(description="Unified diff content")


class MRChanges(BaseModel):
    """Complete MR changes including all file diffs."""

    model_config = ConfigDict(strict=True)

    changes: list[ChangedFile] = Field(
        default_factory=list, description="List of changed files"
    )


class MergeRequestState(str):
    """MR state values."""

    OPENED = "opened"
    CLOSED = "closed"
    MERGED = "merged"


class DiffRefs(BaseModel):
    """References for creating diff positions."""

    model_config = ConfigDict(strict=True)

    base_sha: str = Field(description="Base commit SHA")
    head_sha: str = Field(description="Head commit SHA")
    start_sha: str = Field(description="Start commit SHA")


class MergeRequest(BaseModel):
    """Merge Request metadata."""

    model_config = ConfigDict(strict=True)

    id: int = Field(description="MR global ID")
    iid: int = Field(description="MR internal ID within project")
    project_id: int = Field(description="Project ID")
    title: str = Field(description="MR title")
    description: str | None = Field(default=None, description="MR description")
    state: str = Field(description="MR state (opened, closed, merged)")
    source_branch: str = Field(description="Source branch name")
    target_branch: str = Field(description="Target branch name")
    author: Author = Field(description="MR author")
    created_at: datetime = Field(description="When the MR was created")
    updated_at: datetime = Field(description="When the MR was last updated")
    web_url: str = Field(description="Web URL to the MR")
    sha: str = Field(description="Head commit SHA")
    diff_refs: DiffRefs | None = Field(default=None, description="Diff references")
    labels: list[str] = Field(default_factory=list, description="Applied labels")
    draft: bool = Field(default=False, description="Is this a draft MR")


class Note(BaseModel):
    """A GitLab note/comment."""

    model_config = ConfigDict(strict=True)

    id: int = Field(description="Note ID")
    body: str = Field(description="Note body")
    author: Author = Field(description="Note author")
    created_at: datetime = Field(description="When the note was created")
    system: bool = Field(default=False, description="Is this a system note")
    noteable_type: str = Field(default="MergeRequest", description="Type of noteable")


class Discussion(BaseModel):
    """A GitLab discussion (thread of notes)."""

    model_config = ConfigDict(strict=True)

    id: str = Field(description="Discussion ID")
    notes: list[Note] = Field(default_factory=list, description="Notes in discussion")


# Webhook payload models
class WebhookProject(BaseModel):
    """Project info from webhook."""

    model_config = ConfigDict(strict=True)

    id: int = Field(description="Project ID")
    name: str = Field(description="Project name")
    web_url: str = Field(description="Project web URL")
    namespace: str | None = Field(default=None, description="Namespace")
    path_with_namespace: str | None = Field(
        default=None, description="Full project path"
    )


class WebhookMRAttributes(BaseModel):
    """MR attributes from webhook."""

    model_config = ConfigDict(strict=True)

    iid: int = Field(description="MR internal ID")
    title: str = Field(description="MR title")
    state: str = Field(description="MR state")
    action: str = Field(description="Webhook action (open, update, reopen, etc.)")
    source_branch: str = Field(description="Source branch")
    target_branch: str = Field(description="Target branch")
    last_commit: Commit | None = Field(default=None, description="Last commit info")
    description: str | None = Field(default=None, description="MR description")
    draft: bool = Field(default=False, description="Is draft MR")


class GitLabMRWebhook(BaseModel):
    """GitLab Merge Request webhook payload."""

    model_config = ConfigDict(strict=True)

    object_kind: str = Field(description="Event type (merge_request)")
    event_type: str = Field(description="Event type")
    project: WebhookProject = Field(description="Project info")
    object_attributes: WebhookMRAttributes = Field(description="MR attributes")


class ReviewRequest(BaseModel):
    """Internal review request."""

    model_config = ConfigDict(strict=True)

    platform: str = Field(description="Platform (gitlab, github)")
    project_id: int = Field(description="Project ID")
    mr_iid: int = Field(description="MR internal ID")
    project_path: str = Field(description="Full project path")
    action: str = Field(description="Action that triggered the review")
    sha: str = Field(description="Head commit SHA")
    source_branch: str = Field(description="Source branch")
    target_branch: str = Field(description="Target branch")
    title: str = Field(description="MR title")
    author_username: str = Field(description="MR author username")
    force: bool = Field(
        default=False, description="Force re-review even if already reviewed"
    )
