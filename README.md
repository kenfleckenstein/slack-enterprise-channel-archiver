# Inactive Channel Archiver

Automatically identify and archive inactive Slack channels across an Enterprise Grid organization — without joining any channel.

Channels with no activity in 18+ months (configurable) are archived via the Slack Admin API using only a user-level OAuth token. No bot joins, no channel membership changes, no noise.

## How It Works

The script calls `admin.conversations.search` to list all non-archived channels across one or more workspaces, then filters to those below the inactivity threshold. Each eligible channel is archived via `admin.conversations.archive`. Both API calls are admin-level operations that require no channel membership — the script never joins anything.

### Failures and Externally Hosted Channels

Some channels visible in your org are hosted by an external organization — a Slack Connect channel where the other company created and owns it. Your admin token cannot archive a channel your org doesn't own. If an archive call fails, the script assumes this is the reason, logs it to the console, and exports the channel to `channels_external_*.csv` rather than halting. You can use `is_ext_shared` and `connected_team_ids` columns in the CSV to confirm ownership.

## Prerequisites

- Python 3.10+
- Slack Enterprise Grid org
- Org-level admin account (required for `admin.conversations` scopes)
- A Slack app installed to the org with the required user scopes (see [Slack App Setup](#slack-app-setup))

## Setup

**1. Clone the repo and create a virtual environment:**
```bash
git clone https://github.com/your-username/slack-enterprise-channel-archiver.git
cd slack-enterprise-channel-archiver
python3 -m venv .venv
source .venv/bin/activate
```

**2. Install dependencies:**
```bash
pip install -r requirements.txt
```

**3. Configure your environment:**
```bash
cp .env.example .env
```
Edit `.env` and fill in your User OAuth Token:
```
SLACK_USER_TOKEN=xoxp-your-token-here
```

**4. Configure your workspaces:**
```bash
cp constants.example.py constants.py
```
Edit `constants.py` and set your workspace IDs (see [Configuration](#configuration)).

## Slack App Setup

**1.** Go to [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → **From a manifest**

**2.** Select your **Enterprise Grid organization** from the dropdown (not an individual workspace — this is required for `admin.conversations` scopes to be available)

**3.** Paste the contents of `manifest.json` and create the app

**4.** Under **Settings → Install App**, install the app to the org

**5.** Under **OAuth & Permissions**, copy the **User OAuth Token** (starts with `xoxp-`) and add it to your `.env` file

> The Bot Token will not work for this tool. Only the User OAuth Token has access to `admin.conversations` scopes.

**6.** The installing user must be an **org-level admin** on the Enterprise Grid org

## Configuration

All settings live in `constants.py`:

| Constant | Description | Default |
|---|---|---|
| `ARCHIVE_THRESHOLD_DAYS` | Days of inactivity before a channel is eligible for archiving | `540` (18 months) |
| `DRY_RUN` | `True` = preview only, no changes made; `False` = archive live | `True` |
| `EXCLUDE_CHANNELS` | List of channel IDs to always skip | `[]` |
| `WORKSPACE_IDS` | List of Enterprise Grid workspace IDs to target | — |

**Finding your workspace ID:** Go to `slack.com/admin`, select your workspace — the ID (starts with `T`) appears in the URL. You can add multiple workspace IDs to target the full org.

**Excluding a channel:** Add its channel ID to `EXCLUDE_CHANNELS`. Find a channel ID by right-clicking the channel in Slack → **View channel details** → the ID is at the bottom of the **About** tab.

## Usage

**1. Run a dry run first:**

Ensure `DRY_RUN = True` in `constants.py`, then:
```bash
python slack_autoarchive.py
```

Review the exported `channels_in_scope_*.csv` to confirm the list looks correct before archiving anything.

**2. Go live:**

Set `DRY_RUN = False` in `constants.py`, then run again:
```bash
python slack_autoarchive.py
```

Three CSV files are written to the project root on each live run:

| File | Contents |
|---|---|
| `channels_in_scope_*.csv` | All channels that met the inactivity threshold |
| `channels_archived_*.csv` | Archive result per channel (`True`/`False`) |
| `channels_external_*.csv` | Channels that could not be archived, likely externally hosted (only created if failures occur) |

## Utility Scripts

### `scripts/list_channels.py`
Read-only. Exports all channels inactive beyond the threshold to a CSV — no archiving occurs. Useful for auditing before running the main script.
```bash
python scripts/list_channels.py
```

### `scripts/archive_channels.py`
Archives a specific list of channel IDs. Add IDs to `CHANNEL_IDS` at the top of the file, then run:
```bash
python scripts/archive_channels.py
```
Respects `DRY_RUN` from `constants.py`.

## Monitoring and Error Handling

All progress and errors are logged to the console. Rate limits are handled automatically — the script reads the `Retry-After` header and retries after the indicated delay.
