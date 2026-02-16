# Jira Issue Extractor

A standalone script that extracts all useful information from a Jira issue and stores it in the `.coding_agent/` folder.

## Features

- Extracts comprehensive issue information including:
  - Title/Summary and Description
  - Status, Priority, Type
  - Assignee, Reporter, Creator
  - Labels and Components
  - Comments (with full text)
  - Attachments (downloaded locally)
  - Linked Issues
  - Subtasks
  - Sprint information
  - Changelog/History
- Outputs data in both JSON and Markdown formats
- Completely standalone - no dependencies on the rest of the codebase
- Can be run locally or as part of a GitHub workflow

## Prerequisites

### Required Secrets/Environment Variables

| Variable | Description |
|----------|-------------|
| `JIRA_BASE_URL` | Your Jira instance URL (e.g., `https://company.atlassian.net`) |
| `JIRA_USER_EMAIL` | Your Jira account email |
| `JIRA_API_TOKEN` | Your Jira API token |

### Creating a Jira API Token

1. Go to [Atlassian Account Settings](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Click "Create API token"
3. Give it a label (e.g., "GitHub Actions")
4. Copy the generated token

### Setting up GitHub Secrets

1. Go to your repository Settings → Secrets and variables → Actions
2. Add the following secrets:
   - `JIRA_BASE_URL`
   - `JIRA_USER_EMAIL`
   - `JIRA_API_TOKEN`

## Usage

### Running via GitHub Workflow

1. Go to Actions → "Extract Jira Issue"
2. Click "Run workflow"
3. Enter the Jira issue key (e.g., `RND-123`)
4. Click "Run workflow"

The extracted data will be available as a workflow artifact.

### Running Locally

```bash
# Navigate to the script directory
cd .github/scripts/jira_issue_extractor

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export JIRA_BASE_URL="https://your-company.atlassian.net"
export JIRA_USER_EMAIL="your-email@company.com"
export JIRA_API_TOKEN="your-api-token"

# Run the script
python extract_jira_issue.py RND-123

# Or specify a custom output directory
python extract_jira_issue.py RND-123 --output-dir ./my_output

# Skip downloading attachments
python extract_jira_issue.py RND-123 --skip-attachments
```

## Output Structure

```
.coding_agent/
├── issue_info.json      # Complete issue data in JSON format
├── issue_info.md        # Human-readable markdown summary
└── attachments/         # Downloaded attachments (images, files, etc.)
    ├── screenshot.png
    ├── document.pdf
    └── ...
```

### JSON Output (`issue_info.json`)

Contains all extracted data including:
- Basic issue metadata
- Full description (raw ADF, plain text, and rendered HTML)
- All comments with author and timestamps
- Attachment information with local paths
- Issue links and relationships
- Changelog entries

### Markdown Output (`issue_info.md`)

A formatted, human-readable summary suitable for:
- Quick review of issue details
- Sharing with team members
- Documentation purposes

## Troubleshooting

### Common Errors

| Error | Solution |
|-------|----------|
| "Authentication failed" | Check your `JIRA_USER_EMAIL` and `JIRA_API_TOKEN` |
| "Issue not found" | Verify the issue key exists and you have access |
| "Access denied" | Ensure your Jira account has permission to view the issue |
| "Connection error" | Check `JIRA_BASE_URL` is correct and accessible |

### Debugging

Run with verbose output by checking the workflow logs or running locally to see detailed error messages.
