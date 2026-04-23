import csv
import os
import sys
import time
from datetime import datetime
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import constants as co

load_dotenv()
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SLACK_USER_TOKEN = os.environ["SLACK_USER_TOKEN"]


def get_all_channels(client):
    """Fetch all non-archived public and private channels via Admin API."""
    all_channels = []
    cursor = None

    page = 0
    while True:
        params = {
            "team_ids": ",".join(co.WORKSPACE_IDS),
            "search_channel_types": "exclude_archived",
            "limit": 20,
        }
        if cursor:
            params["cursor"] = cursor

        try:
            response = client.admin_conversations_search(**params)
        except SlackApiError as e:
            if e.response["error"] == "ratelimited":
                retry_after = int(e.response.headers.get("Retry-After", 10))
                resume_at = datetime.fromtimestamp(time.time() + retry_after).strftime(
                    "%H:%M:%S"
                )
                print(
                    f"  Rate limited after {len(all_channels)} channels. Resuming at {resume_at} ({retry_after}s)...",
                    file=sys.stderr,
                )
                time.sleep(retry_after)
                continue
            print(f"Error fetching channels: {e.response['error']}", file=sys.stderr)
            sys.exit(1)

        page += 1
        all_channels.extend(response["conversations"])
        total = response.get("total_count", "?")
        print(
            f"  Page {page}: {len(all_channels)}/{total} channels fetched",
            file=sys.stderr,
        )

        cursor = response.get("next_cursor")
        if not cursor:
            break

    seen = set()
    unique = []
    for c in all_channels:
        if c["id"] not in seen and not c.get("is_archived"):
            seen.add(c["id"])
            unique.append(c)
    return unique


def main():
    client = WebClient(token=SLACK_USER_TOKEN)

    print("Fetching channels...", file=sys.stderr)
    channels = get_all_channels(client)
    print(f"Found {len(channels)} active channels.", file=sys.stderr)

    rows = []

    for channel in channels:
        last_activity_ts = channel.get("last_activity_ts")
        # last_activity_ts is in microseconds
        last_activity_date = (
            datetime.fromtimestamp(last_activity_ts / 1_000_000).strftime("%Y-%m-%d")
            if last_activity_ts
            else ""
        )

        connected_team_ids = channel.get("connected_team_ids", [])
        rows.append(
            {
                "channel_id": channel.get("id"),
                "channel_name": channel.get("name", "unknown"),
                "type": "private" if channel.get("is_private") else "public",
                "members": max(channel.get("member_count", 0), 0),
                "last_activity_date": last_activity_date,
                "is_ext_shared": channel.get("is_ext_shared", False),
                "connected_team_ids": "|".join(connected_team_ids)
                if connected_team_ids
                else "",
                "last_activity_ts": last_activity_ts or 0,
            }
        )

    rows.sort(key=lambda x: x["last_activity_ts"])

    threshold_ts = (
        datetime.now().timestamp() - co.ARCHIVE_THRESHOLD_DAYS * 86400
    ) * 1_000_000
    rows = [
        r
        for r in rows
        if r["last_activity_ts"] == 0 or r["last_activity_ts"] < threshold_ts
    ]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"list_channels_export_{'_'.join(co.WORKSPACE_IDS)}_{timestamp}.csv"
    filepath = os.path.join(PROJECT_ROOT, filename)

    with open(filepath, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "channel_id",
                "channel_name",
                "type",
                "members",
                "last_activity_date",
                "workspace",
                "is_ext_shared",
                "connected_team_ids",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Done. {len(rows)} inactive channels written to {filename}", file=sys.stderr)


if __name__ == "__main__":
    main()
