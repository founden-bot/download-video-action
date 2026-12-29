"""What yt-dlp gets by itself on this machine: eight public YouTube videos and eight from other sites, one row each.
Run by hand on GitHub's machines (.github/workflows/measure.yml). Needs nothing but yt-dlp."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

LINKS = (Path(__file__).parent / "sixteen.txt").read_text().split()
got = {"YouTube": [0, 0], "Other sites": [0, 0]}
for link in LINKS:
    site = "YouTube" if "youtube.com" in link else "Other sites"
    with tempfile.TemporaryDirectory() as folder:
        run = subprocess.run([sys.executable, "-m", "yt_dlp", "-q", "--no-warnings", "-f", "b/bv*", "-o", f"{folder}/v.%(ext)s", link],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        size = sum(f.stat().st_size for f in Path(folder).iterdir())
    arrived = run.returncode == 0 and size > 10_000
    got[site][0] += arrived
    got[site][1] += 1
    said = f"{size / 1e6:.1f} MB" if arrived else (run.stderr.strip().splitlines() or ["nothing"])[-1][:160]
    print("arrived" if arrived else "refused", link, said, flush=True)
table = "\n".join(["| | Arrived |", "|---|---|", *(f"| {site} | {n} of {of} |" for site, (n, of) in got.items())])
print(table)
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(summary, "a", encoding="utf-8") as file:
        file.write(table + "\n")
