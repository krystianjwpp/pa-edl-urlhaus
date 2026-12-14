import os
import re
import sys
import requests

# Retrieve the Auth-Key securely from environment variables (e.g., GitHub Secrets)
api_key = os.environ.get("b1b472618dcdea3578764688ef277f1ae230743a43828b86")
if not api_key:
    print("Error: ABUSECH_AUTH_KEY environment variable not set.", file=sys.stderr)
    sys.exit(1)

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

source_url = f"https://urlhaus-api.abuse.ch/v2/files/exports/{api_key}/urls_full.txt"

try:
    response = requests.get(source_url, headers=headers, timeout=30)
    # Abort immediately if HTTP status is 4xx or 5xx (e.g., 401 invalid key, 429 rate limited)
    response.raise_for_status()
except requests.RequestException as e:
    print(f"Failed to fetch URLhaus feed: {e}", file=sys.stderr)
    sys.exit(1)

clean_urls = set()

for line in response.text.splitlines():
    line = line.strip()
    
    # 1. Skip comment headers and empty lines
    if not line or line.startswith('#'):
        continue
        
    # 2. Hard-strip any protocol prefix (http, https, ftp) at the beginning of the line
    processed_line = re.sub(r'^[a-zA-Z]+://', '', line)
        
    if processed_line:
        clean_urls.add(processed_line)

# Safety check: Prevent overwriting the EDL with an empty or truncated file
if len(clean_urls) < 100:
    print(f"Safety abort: Only {len(clean_urls)} URLs parsed. Preserving existing file.", file=sys.stderr)
    sys.exit(1)

# Save the sorted, clean URLs to the flat file
with open("pa-clean-urls.txt", "w", encoding="utf-8") as f:
    for url_path in sorted(clean_urls):
        f.write(f"{url_path}\n")

print(f"Successfully wrote {len(clean_urls)} clean URLs to pa-clean-urls.txt")
