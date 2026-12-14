import os
import re
import sys
import requests
from collections import defaultdict

# ============================================================
# Configuration
# ============================================================

# Number of distinct raw.githubusercontent.com URLs for the
# same GitHub owner before collapsing them to:
#
# raw.githubusercontent.com/OWNER/*
#
GITHUB_AGGREGATION_THRESHOLD = 2

# Your PA-430 URL capacity target.
# The script will FAIL rather than publish an oversized file.
MAX_EDL_ENTRIES = 100000

OUTPUT_FILE = "pa-clean-urls.txt"


# ============================================================
# URLhaus authentication
# ============================================================

# Retrieve the Auth-Key securely from GitHub Secrets /
# environment variables.
api_key = os.environ.get("ABUSECH_AUTH_KEY", "").strip()

if not api_key:
    print(
        "Error: ABUSECH_AUTH_KEY environment variable not set.",
        file=sys.stderr
    )
    sys.exit(1)


# ============================================================
# URLhaus feed
# ============================================================

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

source_url = (
    f"https://urlhaus-api.abuse.ch/v2/files/exports/"
    f"{api_key}/urls_online.txt"
)


# ============================================================
# Download URLhaus feed
# ============================================================

try:
    response = requests.get(
        source_url,
        headers=headers,
        timeout=30
    )

    # Abort immediately on HTTP errors such as:
    # 401, 403, 404, 410, 429, 500, etc.
    response.raise_for_status()

except requests.RequestException as e:
    print(
        f"Failed to fetch URLhaus feed: {e}",
        file=sys.stderr
    )
    sys.exit(1)


# ============================================================
# Initial cleanup and exact deduplication
# ============================================================

clean_urls = set()

for line in response.text.splitlines():

    line = line.strip()

    # Skip empty lines and URLhaus comments
    if not line or line.startswith("#"):
        continue

    # Remove protocol prefixes:
    # http://
    # https://
    # ftp://
    processed_line = re.sub(
        r"^[a-zA-Z][a-zA-Z0-9+.-]*://",
        "",
        line
    )

    processed_line = processed_line.strip()

    if processed_line:
        clean_urls.add(processed_line)


# ============================================================
# Initial feed safety check
# ============================================================

if len(clean_urls) < 100:
    print(
        f"Safety abort: Only {len(clean_urls)} URLs parsed. "
        f"Preserving existing {OUTPUT_FILE}.",
        file=sys.stderr
    )
    sys.exit(1)


original_count = len(clean_urls)

print(
    f"URLhaus returned {original_count:,} unique URLs "
    "after exact deduplication."
)


# ============================================================
# Group raw.githubusercontent.com URLs by GitHub owner
# ============================================================

github_owner_urls = defaultdict(set)

# Everything that is NOT being considered for GitHub
# aggregation goes here.
other_urls = set()


for url in clean_urls:

    # Expected format:
    #
    # raw.githubusercontent.com/OWNER/REPOSITORY/...
    #
    # Capture OWNER only.
    match = re.match(
        r"^raw\.githubusercontent\.com/"
        r"([^/?#]+)/"
        r"(.+)$",
        url,
        flags=re.IGNORECASE
    )

    if match:

        owner = match.group(1)

        # GitHub usernames/organization names contain
        # alphanumeric characters and hyphens.
        #
        # Be conservative. If the owner doesn't look sensible,
        # leave the original URL untouched.
        if re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?",
            owner
        ):
            github_owner_urls[owner.lower()].add(url)
        else:
            other_urls.add(url)

    else:
        other_urls.add(url)


# ============================================================
# Aggregate repeated GitHub raw-content URLs
# ============================================================

final_urls = set(other_urls)

aggregated_owners = 0
collapsed_entries = 0


for owner, urls in github_owner_urls.items():

    url_count = len(urls)

    if url_count >= GITHUB_AGGREGATION_THRESHOLD:

        # Example:
        #
        # raw.githubusercontent.com/thachrocky12345/*
        #
        aggregate_entry = (
            f"raw.githubusercontent.com/{owner}/*"
        )

        final_urls.add(aggregate_entry)

        aggregated_owners += 1

        # N individual entries become one aggregate entry.
        collapsed_entries += url_count - 1

        print(
            f"Aggregated GitHub owner: {owner} "
            f"({url_count:,} URLs -> 1 entry)"
        )

    else:

        # Not enough evidence to justify broadening the block.
        # Retain the exact malicious URLs.
        final_urls.update(urls)


# ============================================================
# Final statistics
# ============================================================

final_count = len(final_urls)

print()
print("===== EDL Processing Summary =====")
print(f"Original unique URLs:       {original_count:,}")
print(f"GitHub owners aggregated:   {aggregated_owners:,}")
print(f"Entries removed by GitHub:  {collapsed_entries:,}")
print(f"Final EDL entries:          {final_count:,}")
print(
    f"GitHub threshold:           "
    f"{GITHUB_AGGREGATION_THRESHOLD}"
)
print(
    f"Configured maximum:         "
    f"{MAX_EDL_ENTRIES:,}"
)
print("==================================")


# ============================================================
# PA-430 limit protection
# ============================================================

if final_count > MAX_EDL_ENTRIES:

    print(
        f"\nSafety abort: Final EDL contains "
        f"{final_count:,} entries, which exceeds the "
        f"{MAX_EDL_ENTRIES:,} configured maximum.",
        file=sys.stderr
    )

    print(
        f"Existing {OUTPUT_FILE} has NOT been overwritten.",
        file=sys.stderr
    )

    sys.exit(1)


# ============================================================
# Extra output safety check
# ============================================================

if final_count < 100:

    print(
        f"Safety abort: Aggregation resulted in only "
        f"{final_count:,} entries. "
        f"Preserving existing {OUTPUT_FILE}.",
        file=sys.stderr
    )

    sys.exit(1)


# ============================================================
# Write Palo Alto EDL
# ============================================================

try:

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8",
        newline="\n"
    ) as f:

        for url_path in sorted(final_urls):
            f.write(f"{url_path}\n")

except OSError as e:

    print(
        f"Failed to write {OUTPUT_FILE}: {e}",
        file=sys.stderr
    )

    sys.exit(1)


print()
print(
    f"Successfully wrote {final_count:,} entries "
    f"to {OUTPUT_FILE}"
)
