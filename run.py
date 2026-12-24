"""The step of the action: read its inputs, download, and say what came of every link."""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import uuid
from collections import Counter

VERSION = "1.0.0"
PAGE = "https://suprsonic.ai/get-api-key?utm_source=download-video-action&utm_medium=run"


def given(name: str) -> str:
    return (os.environ.get(f"IN_{name}") or "").strip()


def number(name: str) -> int | None:
    value = given(name)
    if not value:
        return None
    if not value.isdigit():
        raise SystemExit(f"::error::{name.lower().replace('_', '-')} is a whole number, not {value!r}")
    return int(value)


# The key is taken from the environment by everything below, so it is put there before anything is loaded.
if given("API_KEY"):
    os.environ["SUPRSONIC_API_KEY"] = given("API_KEY")

from bulk_video_downloader import AUDIO_CREDITS, FORMATS, QUALITIES, VIDEO_CREDITS, download, expand, links_in  # noqa: E402
from bulk_video_downloader.cli import COLUMNS, account, many, row_of  # noqa: E402


def one_line(text: object, most: int = 200) -> str:
    return " ".join(str(text).split())[:most]


def cell(text: object) -> str:
    """Text a Markdown table shows as it is written."""
    return re.sub(r"([\\|<>*_`\[\]])", r"\\\1", one_line(text))


def notice(kind: str, text: str) -> None:
    """A line GitHub shows on the run's page."""
    print(f"::{kind}::" + text.replace("%", "%25").replace("\r", "").replace("\n", "%0A"), flush=True)


def write(where: str, text: str) -> None:
    path = os.environ.get(where)
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(text + "\n")


def output(name: str, value: object) -> None:
    end = uuid.uuid4().hex
    write("GITHUB_OUTPUT", f"{name}<<{end}\n{value}\n{end}")


def wanted_links() -> list[str]:
    said = given("LINKS")
    if "\n" not in said and os.path.isfile(said):
        with open(said, encoding="utf-8-sig", errors="replace") as file:
            said = file.read()
    return links_in(said)


def next_step(at_wall: list, price: int) -> str:
    """What gets the videos their sites kept from this machine, said once for all of them."""
    need = many(len(at_wall) * price, "credit")
    reasons = {video.reason for video in at_wall}
    if "no_key" in reasons:
        return (f"YouTube and other sites turn many of GitHub's machines away. With a key these are fetched from elsewhere, for at "
                f"most {need}, and one that does not arrive costs nothing. Get a key with 25 free credits at {PAGE} , save it as the "
                "repository secret SUPRSONIC_API_KEY, and give it to this step: api-key: ${{ secrets.SUPRSONIC_API_KEY }}")
    if "no_credits" in reasons:
        link = next((video.help_link for video in at_wall if video.help_link), PAGE)
        offer = (account(len(at_wall) * price).get("need") or {}).get("offer") or {}
        if offer.get("url"):
            return (f"The key's credits are used up. These need at most {need}. ${offer['price_usd']} buys "
                    f"{offer['credits']:,} credits once, with no subscription: {offer['url']}")
        return f"The key's credits are used up. These need at most {need}. Add credits at {link}"
    return f"max-credits was reached. These need at most {need} more."


def main() -> int:
    folder, form, quality = given("FOLDER") or "videos", given("FORMAT") or "mp4", given("QUALITY") or "1080"
    if form not in FORMATS:
        notice("error", f"format is one of {', '.join(FORMATS)}, not {form!r}")
        return 1
    if quality not in QUALITIES:
        notice("error", f"quality is one of {', '.join(QUALITIES)}, not {quality!r}")
        return 1
    limit, workers, most, archive = number("LIMIT"), number("WORKERS") or 4, number("MAX_CREDITS"), given("ARCHIVE")
    price = VIDEO_CREDITS if form == "mp4" else AUDIO_CREDITS

    links = wanted_links()
    if not links:
        notice("error", "links holds no link and is not the path of a file with links in it")
        return 1
    videos: list[str] = []
    unread = 0
    for link in links:
        try:
            found = expand(link, limit)
        except Exception as error:
            unread += 1
            notice("warning", f"Could not read the list at {link}: {one_line(error)}")
            continue
        if len(found) > 1:
            print(f"{link}: {many(len(found), 'video')}", flush=True)
        videos += found
    videos = list(dict.fromkeys(videos))
    known: set[str] = set()
    if archive and os.path.isfile(archive):
        with open(archive, encoding="utf-8") as file:
            known = {line.strip() for line in file if line.strip()}
    new = [link for link in videos if link not in known]
    if len(new) < len(videos):
        print(f"{many(len(videos) - len(new), 'video')} downloaded by an earlier run, {len(new):,} new", flush=True)

    os.makedirs(folder, exist_ok=True)
    report = os.path.join(folder, "report.csv")
    if archive:
        os.makedirs(os.path.dirname(os.path.abspath(archive)), exist_ok=True)
        open(archive, "a", encoding="utf-8").close()
    results = []
    with open(report, "w", encoding="utf-8", newline="") as file:
        rows = csv.DictWriter(file, COLUMNS)
        rows.writeheader()
        for place, video in enumerate(download(
                new, folder, form, quality, workers=workers, max_credits=most, api_first=given("API_FIRST").lower() == "true",
                via=f"download-video-action/{VERSION}"), 1):
            results.append(video)
            rows.writerow(row_of(video, folder))
            file.flush()
            if video.status == "done":
                how = "free" if video.source == "site" else many(video.credits, "credit")
                print(f"[{place}/{len(new)}] {os.path.basename(video.file)}  {video.size / 1024 / 1024:.1f} MB, {how}", flush=True)
                if archive:
                    with open(archive, "a", encoding="utf-8") as list_file:
                        list_file.write(video.link + "\n")
            else:
                print(f"[{place}/{len(new)}] not downloaded: {video.link}  {one_line(video.error, 300)}", flush=True)

    done = [video for video in results if video.status == "done"]
    missing = [video for video in results if video.status != "done"]
    at_wall = [video for video in missing if video.reason in ("no_key", "no_credits", "limit")]
    credits = sum(video.credits for video in results)
    output("folder", folder)
    output("files", json.dumps([os.path.relpath(file).replace(os.sep, "/") for video in done for file in video.files]))
    output("count", len(done))
    output("failed", len(missing) + unread)
    output("credits", credits)
    output("report", report)

    free = sum(video.source == "site" for video in done)
    said = (f"{many(len(done), 'video')} saved in {folder} ({free:,} free, {len(done) - free:,} with the key for "
            f"{many(credits, 'credit')}), {len(missing):,} not" if results else "Nothing new to download")
    print(f"\n{said}", flush=True)
    summary = [f"### {said}", ""]
    if results:
        summary += ["| Video | Result |", "|---|---|"]
        for video in results[:200]:
            what = (f"{video.size / 1024 / 1024:.1f} MB, " + ("free" if video.source == "site" else many(video.credits, "credit"))
                    if video.status == "done" else cell(re.sub(r"^\S+: ", "", video.error)))
            summary.append(f"| [{cell(video.title or video.link)}]({video.link}) | {what} |")
        if len(results) > 200:
            summary.append(f"\nAnd {len(results) - 200:,} more, in {report}.")
    step = next_step(at_wall, price) if at_wall else ""
    if step:
        summary += ["", step.replace(" , save", ", save")]
        for words, count in Counter(re.sub(r"^\S+: ", "", video.error).rstrip(".") for video in at_wall).most_common(3):
            print(f"  {count:,} x {words[:160]}", flush=True)
    write("GITHUB_STEP_SUMMARY", "\n".join(summary))

    failed = bool(missing or unread)
    stop = failed and (given("STRICT").lower() == "true" or not done)
    if step:
        notice("error" if stop else "warning", f"{many(len(at_wall), 'video')} not given by the site itself. {step}")
    elif failed:
        notice("error" if stop else "warning", f"{many(len(missing) + unread, 'link')} not downloaded: the list and each reason are in {report}")
    return 1 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
