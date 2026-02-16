"""
Script to add a comment to a Jira issue with a PR link.

This script adds a comment to a Jira issue indicating that a pull request is ready for review.

Usage:
    python add_jira_comment.py --issue_key RND-123 --pr_url https://github.com/owner/repo/pull/123

Environment Variables Required:
    JIRA_BASE_URL: The base URL of your Jira instance (e.g., https://company.atlassian.net)
    JIRA_USER_EMAIL: The email address for Jira authentication
    JIRA_API_TOKEN: The API token for Jira authentication
    JIRA_ISSUE_KEY: The Jira issue key (alternative to --issue_key argument)
    PR_URL: The URL of the pull request (alternative to --pr_url argument)
"""

import argparse
import os
import subprocess
import sys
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


class JiraCommenter:
    """Adds comments to Jira issues using the REST API."""

    def __init__(self, base_url: str, email: str, api_token: str):
        """
        Initialize the Jira commenter.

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

    def add_comment(self, issue_key: str, comment_text: str) -> dict[str, Any]:
        """
        Add a comment to a Jira issue.

        Args:
            issue_key: The Jira issue key (e.g., RND-123)
            comment_text: The text content of the comment

        Returns:
            Dictionary containing the response from the API

        Raises:
            requests.HTTPError: If the API request fails
        """
        url = f"{self.base_url}/rest/api/3/issue/{issue_key}/comment"

        # Create comment body in ADF (Atlassian Document Format)
        # Convert plain text to ADF format
        body = {
            "body": {
                "type": "doc",
                "version": 1,
                "content": [
                    {
                        "type": "paragraph",
                        "content": self._text_to_adf_content(comment_text)
                    }
                ]
            }
        }

        response = self.session.post(url, json=body)
        response.raise_for_status()
        return response.json()

    def _text_to_adf_content(self, text: str) -> list[dict[str, Any]]:
        """
        Convert plain text with markdown-style links to ADF format.

        Args:
            text: Plain text that may contain markdown-style links like [text](url)

        Returns:
            List of ADF content nodes
        """
        import re

        content = []
        # Pattern to match markdown links: [text](url)
        link_pattern = r'\[([^\]]+)\]\(([^)]+)\)'

        last_index = 0
        for match in re.finditer(link_pattern, text):
            # Add text before the link
            if match.start() > last_index:
                before_text = text[last_index:match.start()]
                if before_text:
                    content.append({"type": "text", "text": before_text})

            # Add the link
            link_text = match.group(1)
            link_url = match.group(2)
            content.append({
                "type": "text",
                "text": link_text,
                "marks": [{"type": "link", "attrs": {"href": link_url}}]
            })

            last_index = match.end()

        # Add remaining text after the last link
        if last_index < len(text):
            remaining_text = text[last_index:]
            if remaining_text:
                content.append({"type": "text", "text": remaining_text})

        # If no links were found, return the text as-is
        if not content:
            content.append({"type": "text", "text": text})

        return content


def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(
        description="Add a comment to a Jira issue with a PR link",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables:
    JIRA_BASE_URL: The base URL of your Jira instance
    JIRA_USER_EMAIL: The email address for Jira authentication
    JIRA_API_TOKEN: The API token for Jira authentication
    JIRA_ISSUE_KEY: The Jira issue key (alternative to --issue_key)
    PR_URL: The URL of the pull request (alternative to --pr_url)
        """
    )

    parser.add_argument(
        "--issue_key",
        type=str,
        help="Jira issue key (e.g., RND-123). Can also be set via JIRA_ISSUE_KEY env var."
    )
    parser.add_argument(
        "--pr_url",
        type=str,
        help="Pull request URL. Can also be set via PR_URL env var."
    )

    args = parser.parse_args()

    # Get values from arguments or environment variables
    issue_key = args.issue_key or os.environ.get("JIRA_ISSUE_KEY", "")
    pr_url = args.pr_url or os.environ.get("PR_URL", "")

    # Get required environment variables
    base_url = os.environ.get("JIRA_BASE_URL", "")
    email = os.environ.get("JIRA_USER_EMAIL", "")
    api_token = os.environ.get("JIRA_API_TOKEN", "")

    # Validate required parameters
    if not issue_key:
        print("Error: Jira issue key is required. Provide --issue_key or set JIRA_ISSUE_KEY environment variable.", file=sys.stderr)
        sys.exit(1)

    if not pr_url:
        print("Error: PR URL is required. Provide --pr_url or set PR_URL environment variable.", file=sys.stderr)
        sys.exit(1)

    if not base_url:
        print("Error: JIRA_BASE_URL environment variable is required.", file=sys.stderr)
        sys.exit(1)

    if not email:
        print("Error: JIRA_USER_EMAIL environment variable is required.", file=sys.stderr)
        sys.exit(1)

    if not api_token:
        print("Error: JIRA_API_TOKEN environment variable is required.", file=sys.stderr)
        sys.exit(1)

    # Create commenter and add comment
    try:
        commenter = JiraCommenter(base_url, email, api_token)
        comment_text = f"Pull request is ready for review: [{pr_url}]({pr_url})"
        
        print(f"Adding comment to Jira issue {issue_key}...")
        result = commenter.add_comment(issue_key, comment_text)
        print(f"Successfully added comment to Jira issue {issue_key}")
        print(f"Comment ID: {result.get('id', 'N/A')}")
        sys.exit(0)
    except requests.HTTPError as e:
        print(f"Error: Failed to add comment to Jira issue. HTTP {e.response.status_code}: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: Unexpected error occurred: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
