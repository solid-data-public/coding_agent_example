"""
Standalone Jira Issue Extractor Script

This script extracts all useful information from a Jira issue and stores it
in the .coding_agent/ folder at the repository root. It is completely independent
from the rest of the codebase and can be run as part of a GitHub workflow.

Usage:
    python extract_jira_issue.py --issue_key RND-123

Environment Variables Required:
    JIRA_BASE_URL: The base URL of your Jira instance (e.g., https://company.atlassian.net)
    JIRA_USER_EMAIL: The email address for Jira authentication
    JIRA_API_TOKEN: The API token for Jira authentication
    JIRA_ISSUE_KEY: The Jira issue key (alternative to --issue_key argument)

Output:
    Creates a .coding_agent/ directory at the repo root with:
    - issue_info.json: All issue metadata in JSON format
    - issue_info.md: Human-readable markdown summary
    - attachments/: Directory containing downloaded attachments
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import requests


def get_repo_root() -> Path:
    """
    Get the root directory of the git repository.

    Returns:
        Path to the repository root directory
    """
    try:
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
        return Path(result.stdout.strip())
    except subprocess.CalledProcessError:
        # Fallback: look for .git directory by walking up
        current = Path.cwd()
        while current != current.parent:
            if (current / ".git").exists():
                return current
            current = current.parent
        # If no git repo found, use current directory
        return Path.cwd()


class JiraIssueExtractor:
    """Extracts information from Jira issues using the REST API."""

    def __init__(self, base_url: str, email: str, api_token: str):
        """
        Initialize the Jira extractor.

        Args:
            base_url: The base URL of the Jira instance
            email: User email for authentication
            api_token: API token for authentication
        """
        self.base_url = base_url.rstrip("/")
        self.auth = (email, api_token)
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

    def get_issue(self, issue_key: str) -> dict[str, Any]:
        """
        Fetch issue data from Jira API.

        Args:
            issue_key: The Jira issue key (e.g., RND-123)

        Returns:
            Dictionary containing the issue data
        """
        url = f"{self.base_url}/rest/api/3/issue/{issue_key}"
        print(f"Fetching issue {issue_key} from {url}")
        params = {"expand": "renderedFields,changelog,comments"}

        response = self.session.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_comments(self, issue_key: str) -> list[dict[str, Any]]:
        """
        Fetch all comments for an issue.

        Args:
            issue_key: The Jira issue key

        Returns:
            List of comment dictionaries
        """
        url = f"{self.base_url}/rest/api/3/issue/{issue_key}/comment"
        params = {"expand": "renderedBody", "maxResults": 1000}

        response = self.session.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        return data.get("comments", [])

    def download_attachment(self, attachment_url: str, save_path: Path) -> bool:
        """
        Download an attachment from Jira.

        Args:
            attachment_url: URL of the attachment
            save_path: Path where to save the file

        Returns:
            True if download was successful
        """
        try:
            response = self.session.get(attachment_url, stream=True)
            response.raise_for_status()

            save_path.parent.mkdir(parents=True, exist_ok=True)
            with open(save_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            return True
        except requests.RequestException as e:
            print(f"Warning: Failed to download attachment {attachment_url}: {e}")
            return False

    def extract_text_from_adf(self, adf_content: dict | list | str | None) -> str:
        """
        Extract plain text from Atlassian Document Format (ADF).

        Args:
            adf_content: ADF content (can be dict, list, string, or None)

        Returns:
            Extracted plain text
        """
        if adf_content is None:
            return ""

        if isinstance(adf_content, str):
            return adf_content

        if isinstance(adf_content, list):
            return "".join(self.extract_text_from_adf(item) for item in adf_content)

        if isinstance(adf_content, dict):
            # Handle text nodes
            if adf_content.get("type") == "text":
                return adf_content.get("text", "")

            # Handle paragraph, heading, etc.
            if "content" in adf_content:
                text = self.extract_text_from_adf(adf_content["content"])
                # Add newlines for block-level elements
                if adf_content.get("type") in ["paragraph", "heading", "bulletList", "orderedList", "listItem"]:
                    text += "\n"
                return text

            # Handle code blocks
            if adf_content.get("type") == "codeBlock":
                content = adf_content.get("content", [])
                return "```\n" + self.extract_text_from_adf(content) + "\n```\n"

            # Handle media (images, etc.)
            if adf_content.get("type") == "media":
                return f"[Media: {adf_content.get('attrs', {}).get('alt', 'attachment')}]\n"

            # Handle mentions
            if adf_content.get("type") == "mention":
                return f"@{adf_content.get('attrs', {}).get('text', 'user')}"

            # Handle emoji
            if adf_content.get("type") == "emoji":
                return adf_content.get("attrs", {}).get("shortName", "")

            # Handle links
            if adf_content.get("type") == "inlineCard":
                return f"[Link: {adf_content.get('attrs', {}).get('url', '')}]"

        return ""

    def extract_issue_info(self, issue_key: str, output_dir: Path) -> dict[str, Any]:
        """
        Extract all information from a Jira issue.

        Args:
            issue_key: The Jira issue key
            output_dir: Directory to store output files

        Returns:
            Dictionary containing all extracted information
        """
        print(f"Fetching issue {issue_key}...")
        issue_data = self.get_issue(issue_key)
        fields = issue_data.get("fields", {})
        rendered_fields = issue_data.get("renderedFields", {})

        # Extract basic information
        info = {
            "key": issue_key,
            "id": issue_data.get("id"),
            "self": issue_data.get("self"),
            "extracted_at": datetime.utcnow().isoformat() + "Z",
            "summary": fields.get("summary", ""),
            "description": {
                "raw": fields.get("description"),
                "text": self.extract_text_from_adf(fields.get("description")),
                "rendered_html": rendered_fields.get("description", ""),
            },
            "status": {
                "name": fields.get("status", {}).get("name", ""),
                "category": fields.get("status", {}).get("statusCategory", {}).get("name", ""),
            },
            "priority": {
                "name": fields.get("priority", {}).get("name", "") if fields.get("priority") else "",
                "id": fields.get("priority", {}).get("id", "") if fields.get("priority") else "",
            },
            "issue_type": {
                "name": fields.get("issuetype", {}).get("name", ""),
                "description": fields.get("issuetype", {}).get("description", ""),
            },
            "project": {
                "key": fields.get("project", {}).get("key", ""),
                "name": fields.get("project", {}).get("name", ""),
            },
            "created": fields.get("created", ""),
            "updated": fields.get("updated", ""),
            "resolution_date": fields.get("resolutiondate"),
            "resolution": fields.get("resolution", {}).get("name", "") if fields.get("resolution") else None,
            "assignee": self._extract_user_info(fields.get("assignee")),
            "reporter": self._extract_user_info(fields.get("reporter")),
            "creator": self._extract_user_info(fields.get("creator")),
            "labels": fields.get("labels", []),
            "components": [c.get("name", "") for c in fields.get("components", [])],
            "fix_versions": [v.get("name", "") for v in fields.get("fixVersions", [])],
            "affected_versions": [v.get("name", "") for v in fields.get("versions", [])],
            "parent": self._extract_parent_info(fields.get("parent")),
            "subtasks": [
                {"key": st.get("key", ""), "summary": st.get("fields", {}).get("summary", "")}
                for st in fields.get("subtasks", [])
            ],
            "links": self._extract_issue_links(fields.get("issuelinks", [])),
            "epic_link": fields.get("customfield_10014"),  # Common epic link field
            "story_points": fields.get("customfield_10016"),  # Common story points field
            "sprint": self._extract_sprint_info(fields.get("customfield_10020")),  # Common sprint field
        }

        # Extract comments
        print("Fetching comments...")
        comments = self.get_comments(issue_key)
        info["comments"] = []
        for comment in comments:
            comment_info = {
                "id": comment.get("id"),
                "author": self._extract_user_info(comment.get("author")),
                "body": {
                    "raw": comment.get("body"),
                    "text": self.extract_text_from_adf(comment.get("body")),
                    "rendered_html": comment.get("renderedBody", ""),
                },
                "created": comment.get("created", ""),
                "updated": comment.get("updated", ""),
            }
            info["comments"].append(comment_info)

        # Extract attachments and download them
        print("Processing attachments...")
        attachments_dir = output_dir / "attachments"
        info["attachments"] = []
        for attachment in fields.get("attachment", []):
            attachment_info = {
                "id": attachment.get("id"),
                "filename": attachment.get("filename", ""),
                "size": attachment.get("size", 0),
                "mime_type": attachment.get("mimeType", ""),
                "created": attachment.get("created", ""),
                "author": self._extract_user_info(attachment.get("author")),
                "content_url": attachment.get("content", ""),
                "thumbnail_url": attachment.get("thumbnail", ""),
                "local_path": None,
            }

            # Download the attachment
            if attachment_info["content_url"]:
                safe_filename = self._sanitize_filename(attachment_info["filename"])
                local_path = attachments_dir / safe_filename
                if self.download_attachment(attachment_info["content_url"], local_path):
                    attachment_info["local_path"] = str(local_path.relative_to(output_dir))
                    print(f"  Downloaded: {safe_filename}")

            info["attachments"].append(attachment_info)

        # Extract changelog (history)
        info["changelog"] = []
        changelog = issue_data.get("changelog", {})
        for history in changelog.get("histories", []):
            history_entry = {
                "id": history.get("id"),
                "author": self._extract_user_info(history.get("author")),
                "created": history.get("created", ""),
                "items": [
                    {"field": item.get("field", ""), "from": item.get("fromString", ""), "to": item.get("toString", "")}
                    for item in history.get("items", [])
                ],
            }
            info["changelog"].append(history_entry)

        return info

    def _extract_user_info(self, user: dict | None) -> dict[str, str] | None:
        """Extract user information from a Jira user object."""
        if not user:
            return None
        return {
            "account_id": user.get("accountId", ""),
            "display_name": user.get("displayName", ""),
            "email": user.get("emailAddress", ""),
            "active": user.get("active", True),
        }

    def _extract_parent_info(self, parent: dict | None) -> dict[str, str] | None:
        """Extract parent issue information."""
        if not parent:
            return None
        return {"key": parent.get("key", ""), "summary": parent.get("fields", {}).get("summary", "")}

    def _extract_issue_links(self, links: list) -> list[dict[str, Any]]:
        """Extract issue link information."""
        extracted = []
        for link in links:
            link_info = {
                "type": link.get("type", {}).get("name", ""),
                "inward_description": link.get("type", {}).get("inward", ""),
                "outward_description": link.get("type", {}).get("outward", ""),
            }
            if "inwardIssue" in link:
                link_info["direction"] = "inward"
                link_info["issue"] = {
                    "key": link["inwardIssue"].get("key", ""),
                    "summary": link["inwardIssue"].get("fields", {}).get("summary", ""),
                }
            elif "outwardIssue" in link:
                link_info["direction"] = "outward"
                link_info["issue"] = {
                    "key": link["outwardIssue"].get("key", ""),
                    "summary": link["outwardIssue"].get("fields", {}).get("summary", ""),
                }
            extracted.append(link_info)
        return extracted

    def _extract_sprint_info(self, sprint_field: list | None) -> list[dict[str, str]]:
        """Extract sprint information."""
        if not sprint_field:
            return []
        sprints = []
        for sprint in sprint_field:
            if isinstance(sprint, dict):
                sprints.append(
                    {
                        "name": sprint.get("name", ""),
                        "state": sprint.get("state", ""),
                        "start_date": sprint.get("startDate", ""),
                        "end_date": sprint.get("endDate", ""),
                    }
                )
        return sprints

    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for safe filesystem storage."""
        # Replace problematic characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, "_")
        return filename


def generate_markdown_summary(info: dict[str, Any]) -> str:
    """
    Generate a human-readable markdown summary of the issue.

    Args:
        info: Dictionary containing issue information

    Returns:
        Markdown formatted string
    """
    lines = []

    # Header
    lines.append(f"# {info['key']}: {info['summary']}")
    lines.append("")

    # Basic Info Table
    lines.append("## Basic Information")
    lines.append("")
    lines.append("| Field | Value |")
    lines.append("|-------|-------|")
    lines.append(f"| **Key** | {info['key']} |")
    lines.append(f"| **Type** | {info['issue_type']['name']} |")
    lines.append(f"| **Status** | {info['status']['name']} ({info['status']['category']}) |")
    lines.append(f"| **Priority** | {info['priority']['name']} |")
    lines.append(f"| **Project** | {info['project']['name']} ({info['project']['key']}) |")
    if info.get("assignee"):
        lines.append(f"| **Assignee** | {info['assignee']['display_name']} |")
    if info.get("reporter"):
        lines.append(f"| **Reporter** | {info['reporter']['display_name']} |")
    lines.append(f"| **Created** | {info['created']} |")
    lines.append(f"| **Updated** | {info['updated']} |")
    if info.get("resolution"):
        lines.append(f"| **Resolution** | {info['resolution']} |")
    if info.get("labels"):
        lines.append(f"| **Labels** | {', '.join(info['labels'])} |")
    if info.get("components"):
        lines.append(f"| **Components** | {', '.join(info['components'])} |")
    lines.append("")

    # Parent/Epic
    if info.get("parent"):
        lines.append("## Parent Issue")
        lines.append(f"- [{info['parent']['key']}] {info['parent']['summary']}")
        lines.append("")

    # Description
    lines.append("## Description")
    lines.append("")
    description_text = info.get("description", {}).get("text", "").strip()
    if description_text:
        lines.append(description_text)
    else:
        lines.append("_No description provided_")
    lines.append("")

    # Linked Issues
    if info.get("links"):
        lines.append("## Linked Issues")
        lines.append("")
        for link in info["links"]:
            direction_text = (
                link.get("outward_description")
                if link.get("direction") == "outward"
                else link.get("inward_description")
            )
            issue = link.get("issue", {})
            lines.append(f"- **{direction_text}**: [{issue.get('key')}] {issue.get('summary')}")
        lines.append("")

    # Subtasks
    if info.get("subtasks"):
        lines.append("## Subtasks")
        lines.append("")
        for subtask in info["subtasks"]:
            lines.append(f"- [{subtask['key']}] {subtask['summary']}")
        lines.append("")

    # Attachments
    if info.get("attachments"):
        lines.append("## Attachments")
        lines.append("")
        for attachment in info["attachments"]:
            local_path = attachment.get("local_path", "")
            filename = attachment.get("filename", "unknown")
            size_kb = attachment.get("size", 0) / 1024
            mime_type = attachment.get("mime_type", "")

            if local_path:
                # Check if it's an image
                if mime_type.startswith("image/"):
                    lines.append(f"### {filename}")
                    lines.append(f"![{filename}]({local_path})")
                else:
                    lines.append(f"- [{filename}]({local_path}) ({size_kb:.1f} KB)")
            else:
                lines.append(f"- {filename} ({size_kb:.1f} KB) - _download failed_")
        lines.append("")

    # Recent Comments
    if info.get("comments"):
        lines.append("## Recent Comments")
        lines.append("")
        for i, comment in enumerate(info["comments"][-10:], 1):
            author = comment.get("author", {}).get("display_name", "Unknown")
            created = comment.get("created", "")
            body = comment.get("body", {}).get("text", "").strip()
            lines.append(f"### Comment {i} - {author} ({created})")
            lines.append("")
            lines.append(body if body else "_Empty comment_")
            lines.append("")

    # Footer
    lines.append("---")
    lines.append(f"_Extracted at: {info.get('extracted_at', 'N/A')}_")

    return "\n".join(lines)


def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(
        description="Extract Jira issue information and store it in .coding_agent/ folder",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables:
  JIRA_BASE_URL     Base URL of your Jira instance (e.g., https://company.atlassian.net)
  JIRA_USER_EMAIL   Email address for Jira authentication
  JIRA_API_TOKEN    API token for Jira authentication

Examples:
  python extract_jira_issue.py --issue_key RND-123
  JIRA_ISSUE_KEY=RND-123 python extract_jira_issue.py
        """,
    )
    parser.add_argument("--issue_key", default="", help="The Jira issue key (e.g., RND-123)")
    parser.add_argument("--skip-attachments", action="store_true", help="Skip downloading attachments")

    args = parser.parse_args()

    # Get configuration from environment variables
    base_url = os.environ.get("JIRA_BASE_URL")
    email = os.environ.get("JIRA_USER_EMAIL")
    api_token = os.environ.get("JIRA_API_TOKEN")
    issue_key = args.issue_key or os.environ.get("JIRA_ISSUE_KEY")

    # Validate required environment variables
    missing_vars = []
    if not base_url:
        missing_vars.append("JIRA_BASE_URL")
    if not email:
        missing_vars.append("JIRA_USER_EMAIL")
    if not api_token:
        missing_vars.append("JIRA_API_TOKEN")
    if not issue_key:
        missing_vars.append("JIRA_ISSUE_KEY")

    if missing_vars:
        print(f"Error: Missing required environment variables: {', '.join(missing_vars)}")
        print("\nPlease set the following environment variables:")
        print("  JIRA_BASE_URL     - Your Jira instance URL (e.g., https://company.atlassian.net)")
        print("  JIRA_USER_EMAIL   - Your Jira account email")
        print("  JIRA_API_TOKEN    - Your Jira API token")
        print("  JIRA_ISSUE_KEY    - The Jira issue key to extract (e.g., RND-123)")
        sys.exit(1)

    # Validate issue key format
    issue_key = issue_key.upper()
    if "-" not in issue_key:
        print(f"Error: Invalid issue key format: {args.issue_key}")
        print("Issue key should be in format: PROJECT-NUMBER (e.g., RND-123)")
        sys.exit(1)

    # Set up output directory in repo root
    repo_root = get_repo_root()
    coding_agent_dir = repo_root / ".coding_agent"
    
    # Delete existing .coding_agent directory to clean up previous tickets
    if coding_agent_dir.exists():
        print(f"Cleaning up existing .coding_agent directory...")
        shutil.rmtree(coding_agent_dir)
        print(f"Deleted existing .coding_agent directory")
    
    # Create subdirectory with ticket key (replace - with _)
    ticket_key_dir = issue_key.replace("-", "_")
    output_dir = coding_agent_dir / ticket_key_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {output_dir}")

    try:
        # Initialize extractor and fetch issue info
        extractor = JiraIssueExtractor(base_url, email, api_token)
        info = extractor.extract_issue_info(issue_key, output_dir)

        # If skip-attachments flag is set, clear attachment downloads
        if args.skip_attachments:
            for attachment in info.get("attachments", []):
                attachment["local_path"] = None

        # Save JSON output
        json_path = output_dir / "issue_info.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2, ensure_ascii=False)
        print(f"\nSaved JSON data to: {json_path}")

        # Generate and save markdown summary
        markdown_content = generate_markdown_summary(info)
        md_path = output_dir / "issue_info.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(markdown_content)
        print(f"Saved markdown summary to: {md_path}")

        # Summary
        print(f"\n{'='*60}")
        print(f"Successfully extracted issue: {issue_key}")
        print(f"  Title: {info['summary']}")
        print(f"  Status: {info['status']['name']}")
        print(f"  Comments: {len(info.get('comments', []))}")
        print(f"  Attachments: {len(info.get('attachments', []))}")
        print(f"  Output directory: {output_dir.absolute()}")
        print(f"{'='*60}")

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            print(f"Error: Issue '{issue_key}' not found")
        elif e.response.status_code == 401:
            print("Error: Authentication failed. Please check your JIRA_USER_EMAIL and JIRA_API_TOKEN")
        elif e.response.status_code == 403:
            print(f"Error: Access denied to issue '{issue_key}'. Check your permissions.")
        else:
            print(f"Error: HTTP {e.response.status_code} - {e.response.reason}")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"Error: Could not connect to Jira at {base_url}")
        print("Please verify JIRA_BASE_URL is correct and accessible.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
