"""
Process PR Comments Script

This script processes PR comments from GitHub API responses and combines them
into a single JSON file. It handles both issue comments (general PR comments)
and review comments (code review comments).

Usage:
    python process_pr_comments.py

Environment Variables:
    JIRA_ISSUE_KEY: The Jira issue key (e.g., RND-123)

Input:
    Expects the following files in .coding_agent/{ticket_key}/ directory:
    - issue_comments.json: Issue comments from GitHub API
    - review_comments.json: Review comments from GitHub API

Output:
    Creates .coding_agent/{ticket_key}/pr_comments.json with combined comments data
"""

import json
import os
import sys
from pathlib import Path


def get_repo_root() -> Path:
    """
    Get the root directory of the git repository.

    Returns:
        Path to the repository root directory
    """
    try:
        import subprocess
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True
        )
        return Path(result.stdout.strip())
    except Exception:
        # Fallback: look for .git directory by walking up
        current = Path.cwd()
        while current != current.parent:
            if (current / ".git").exists():
                return current
            current = current.parent
        # If no git repo found, use current directory
        return Path.cwd()


def process_comments() -> int:
    """
    Process PR comments from JSON files and combine them.

    Returns:
        Number of comments processed
    """
    repo_root = get_repo_root()
    
    # Get Jira issue key from environment variable
    jira_issue_key = os.environ.get("JIRA_ISSUE_KEY", "")
    if not jira_issue_key:
        print("Error: JIRA_ISSUE_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)
    
    # Create ticket directory path (replace - with _)
    ticket_key_dir = jira_issue_key.replace("-", "_")
    ticket_dir = repo_root / ".coding_agent" / ticket_key_dir
    ticket_dir.mkdir(parents=True, exist_ok=True)

    comments = []

    # Process issue comments
    issue_comments_path = ticket_dir / "issue_comments.json"
    if issue_comments_path.exists():
        try:
            with open(issue_comments_path, 'r', encoding='utf-8') as f:
                issue_comments = json.load(f)

            for comment in issue_comments:
                comments.append({
                    "id": str(comment.get("id", "")),
                    "type": "issue",
                    "author": comment.get("user", {}).get("login", ""),
                    "body": comment.get("body", ""),
                    "created_at": comment.get("created_at", ""),
                    "url": comment.get("html_url", ""),
                    "processed": False
                })
        except json.JSONDecodeError as e:
            print(f"Warning: Failed to parse issue_comments.json: {e}", file=sys.stderr)
        except Exception as e:
            print(f"Warning: Error processing issue comments: {e}", file=sys.stderr)

    # Process review comments
    review_comments_path = ticket_dir / "review_comments.json"
    if review_comments_path.exists():
        try:
            with open(review_comments_path, 'r', encoding='utf-8') as f:
                review_comments = json.load(f)

            for comment in review_comments:
                comments.append({
                    "id": str(comment.get("id", "")),
                    "type": "review",
                    "author": comment.get("user", {}).get("login", ""),
                    "body": comment.get("body", ""),
                    "created_at": comment.get("created_at", ""),
                    "url": comment.get("html_url", ""),
                    "path": comment.get("path", ""),
                    "line": comment.get("line"),
                    "processed": False
                })
        except json.JSONDecodeError as e:
            print(f"Warning: Failed to parse review_comments.json: {e}", file=sys.stderr)
        except Exception as e:
            print(f"Warning: Error processing review comments: {e}", file=sys.stderr)

    # Write combined comments to JSON
    comments_data = {"comments": comments}
    json_path = ticket_dir / "pr_comments.json"
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(comments_data, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(comments)} comments to {json_path}")
    return len(comments)


def main():
    """Main entry point for the script."""
    try:
        comment_count = process_comments()
        sys.exit(0)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
