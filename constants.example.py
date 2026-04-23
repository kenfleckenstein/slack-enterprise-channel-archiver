"""Archive Settings"""

ARCHIVE_THRESHOLD_DAYS = 540  # 18 months
DRY_RUN = True

"""Channel Filters"""
# Channel IDs to never archive (e.g. company-wide or compliance channels)
EXCLUDE_CHANNELS = []

"""Workspace Config"""
# Find your workspace ID at slack.com/admin — it starts with T
WORKSPACE_IDS = [
    "TXXXXXXXXX",
]
