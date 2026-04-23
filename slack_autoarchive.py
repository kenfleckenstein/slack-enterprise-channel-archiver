import csv
import os
import sys
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import constants as co

load_dotenv()
SLACK_USER_TOKEN = os.environ["SLACK_USER_TOKEN"]
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def _get_all_channels(client: WebClient) -> list[dict]:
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
                    f"  Rate limited after {len(all_channels)} channels. Resuming at {resume_at} ({retry_after}s)..."
                )
                time.sleep(retry_after)
                continue
            print(f"Error fetching channels: {e.response['error']}")
            sys.exit(1)

        page += 1
        all_channels.extend(response["conversations"])
        total = response.get("total_count", "?")
        print(f"  Page {page}: {len(all_channels)}/{total} channels fetched")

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


def _archive_channel(client: WebClient, channel_id: str, channel_name: str) -> str:
    """Archive a channel using Admin API without joining it."""
    try:
        client.admin_conversations_archive(channel_id=channel_id)
        return "archived"
    except SlackApiError as e:
        error = e.response["error"]
        if error == "ratelimited":
            retry_after = int(e.response.headers.get("Retry-After", 10))
            resume_at = datetime.fromtimestamp(time.time() + retry_after).strftime(
                "%H:%M:%S"
            )
            print(f"  Rate limited. Resuming at {resume_at} ({retry_after}s)...")
            time.sleep(retry_after)
            return _archive_channel(client, channel_id, channel_name)
        print(f"  Could not archive - likely externally-hosted ({error})")
        return "failed"


def _export_csv(rows: list[dict], fieldnames: list[str], filename: str) -> str:
    """Write rows to a CSV file in the project root."""
    filepath = os.path.join(PROJECT_ROOT, filename)
    with open(filepath, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return filename


def main() -> None:
    """Fetch inactive channels, export scope report, archive, and export results."""
    client = WebClient(token=SLACK_USER_TOKEN)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    workspace_tag = "_".join(co.WORKSPACE_IDS)

    threshold_date = datetime.now() - timedelta(days=co.ARCHIVE_THRESHOLD_DAYS)
    threshold_ts_microseconds = threshold_date.timestamp() * 1_000_000

    print("Slack Auto-Archive")
    print(f"Archiving channels inactive since: {threshold_date.strftime('%Y-%m-%d')}")
    print(f"Mode: {'DRY RUN (no changes will be made)' if co.DRY_RUN else 'LIVE'}")
    print("Excluding channels in constants.py under EXCLUDE_CHANNELS")
    print()

    print("Fetching channels...")
    all_channels = _get_all_channels(client)
    print(f"Found {len(all_channels)} active channels\n")

    scope_rows = []
    archive_candidates = []

    for channel in all_channels:
        channel_id = channel.get("id")
        channel_name = channel.get("name", "unknown")
        last_activity_ts = channel.get("last_activity_ts")
        connected_team_ids = channel.get("connected_team_ids", [])

        if not channel_id:
            continue
        if channel_id in co.EXCLUDE_CHANNELS:
            continue
        if not last_activity_ts or last_activity_ts >= threshold_ts_microseconds:
            continue

        last_activity_date = datetime.fromtimestamp(
            last_activity_ts / 1_000_000
        ).strftime("%Y-%m-%d")

        scope_rows.append(
            {
                "channel_id": channel_id,
                "channel_name": channel_name,
                "type": "private" if channel.get("is_private") else "public",
                "members": max(channel.get("member_count", 0), 0),
                "last_activity_date": last_activity_date,
                "is_ext_shared": channel.get("is_ext_shared", False),
                "connected_team_ids": "|".join(connected_team_ids)
                if connected_team_ids
                else "",
            }
        )
        archive_candidates.append((channel_id, channel_name))

    scope_filename = _export_csv(
        scope_rows,
        [
            "channel_id",
            "channel_name",
            "type",
            "members",
            "last_activity_date",
            "is_ext_shared",
            "connected_team_ids",
        ],
        f"channels_in_scope_{workspace_tag}_{timestamp}.csv",
    )
    print(f"{len(scope_rows)} channels in scope → {scope_filename}\n")

    archive_rows = []
    external_rows = []
    archived_count = 0
    failed_count = 0

    for i, (channel_id, channel_name) in enumerate(archive_candidates, 1):
        print(f"[{i}/{len(archive_candidates)}] #{channel_name}", end=" ")

        if co.DRY_RUN:
            print("DRY RUN: Would archive")
            archive_rows.append(
                {
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "archived": "TRUE",
                }
            )
            archived_count += 1
        else:
            result = _archive_channel(client, channel_id, channel_name)
            if result == "archived":
                print("Archived")
                archive_rows.append(
                    {
                        "channel_id": channel_id,
                        "channel_name": channel_name,
                        "archived": "TRUE",
                    }
                )
                archived_count += 1
            else:
                archive_rows.append(
                    {
                        "channel_id": channel_id,
                        "channel_name": channel_name,
                        "archived": "FALSE",
                    }
                )
                external_rows.append(
                    {"channel_id": channel_id, "channel_name": channel_name}
                )
                failed_count += 1

    archive_filename = _export_csv(
        archive_rows,
        ["channel_id", "channel_name", "archived"],
        f"channels_archived_{workspace_tag}_{timestamp}.csv",
    )

    external_filename = None
    if external_rows:
        external_filename = _export_csv(
            external_rows,
            ["channel_id", "channel_name"],
            f"channels_external_{workspace_tag}_{timestamp}.csv",
        )

    print()
    print("=" * 60)
    print("Summary:")
    print(f"  Channels in scope:  {len(scope_rows)}")
    print(f"  Archived:           {archived_count}")
    if failed_count:
        print(f"  Externally-hosted (could not archive): {failed_count}")
    print(f"  Mode: {'DRY RUN' if co.DRY_RUN else 'LIVE'}")
    print("  Reports:")
    print(f"    {scope_filename}")
    print(f"    {archive_filename}")
    if external_filename:
        print(f"    {external_filename}")
    print("=" * 60)


if __name__ == "__main__":
    main()
