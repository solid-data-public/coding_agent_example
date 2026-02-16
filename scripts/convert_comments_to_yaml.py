"""
Convert Comments to YAML Script

This script converts PR comments from JSON format to YAML format.

Usage:
    python convert_comments_to_yaml.py

Environment Variables:
    JIRA_ISSUE_KEY: The Jira issue key (e.g., RND-123)

Input:
    Expects .coding_agent/{ticket_key}/pr_comments.json file

Output:
    Creates .coding_agent/{ticket_key}/pr_comments.yaml with the same data in YAML format
"""

import json
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Error: PyYAML is required. Install it with: pip install pyyaml", file=sys.stderr)
    sys.exit(1)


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


def convert_to_yaml() -> int:
    """
    Convert PR comments from JSON to YAML.

    Returns:
        Number of comments converted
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

    # Read JSON file
    json_path = ticket_dir / "pr_comments.json"
    if not json_path.exists():
        print(f"No pr_comments.json found at {json_path}", file=sys.stderr)
        return 0

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            comments_data = json.load(f)

        # Write YAML file
        yaml_path = ticket_dir / "pr_comments.yaml"
        with open(yaml_path, 'w', encoding='utf-8') as f:
            yaml.dump(
                comments_data,
                f,
                default_flow_style=False,
                sort_keys=False,
                allow_unicode=True
            )

        comment_count = len(comments_data.get('comments', []))
        print(f"Converted {comment_count} comments to YAML")
        return comment_count
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse pr_comments.json: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def main():
    """Main entry point for the script."""
    try:
        convert_to_yaml()
        sys.exit(0)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
