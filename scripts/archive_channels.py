import os
import sys
import time
from datetime import datetime
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import constants as co

load_dotenv()
SLACK_USER_TOKEN = os.environ["SLACK_USER_TOKEN"]

# Paste channel IDs to archive here
CHANNEL_IDS = []


def archive_channel(client, channel_id):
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
            return archive_channel(client, channel_id)
        print(f"  Could not archive - likely externally-hosted ({error})")
        return "failed"


def main():
    if not CHANNEL_IDS:
        print("No channel IDs defined in CHANNEL_IDS. Exiting.")
        sys.exit(0)

    client = WebClient(token=SLACK_USER_TOKEN)

    print("Archive Channel List")
    print(f"Channels to process: {len(CHANNEL_IDS)}")
    print(f"Mode: {'DRY RUN (no changes will be made)' if co.DRY_RUN else 'LIVE'}")
    print()

    archived = 0
    failed = 0

    for i, channel_id in enumerate(CHANNEL_IDS, 1):
        print(f"[{i}/{len(CHANNEL_IDS)}] {channel_id}", end=" ")
        if co.DRY_RUN:
            print("DRY RUN: Would archive")
            archived += 1
        else:
            if archive_channel(client, channel_id) == "archived":
                print("Archived")
                archived += 1
            else:
                failed += 1

    print()
    print("=" * 40)
    print(f"Archived: {archived}")
    if failed:
        print(f"Could not archive (likely externally-hosted): {failed}")
    print(f"Mode: {'DRY RUN' if co.DRY_RUN else 'LIVE'}")
    print("=" * 40)


if __name__ == "__main__":
    main()
