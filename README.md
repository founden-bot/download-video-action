# Download videos in GitHub Actions

A GitHub Action that downloads videos in a workflow: YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, X (Twitter),
Vimeo and the [other sites yt-dlp reads](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). As MP4, or the sound
as MP3 or M4A.

```yaml
- uses: founden-bot/download-video-action@v1
  with:
    links: |
      https://www.youtube.com/watch?v=jNQXAC9IVRw
      https://www.tiktok.com/@scout2015/video/6718335390845095173
```

The videos are in `videos/`, and the run's page lists what came of every link. Nothing has to be installed or set up first:
yt-dlp, FFmpeg and the JavaScript runtime YouTube needs come with it, in their newest versions.

## "Sign in to confirm you're not a bot"

YouTube turns most of GitHub's machines away with this message, and it changes a browser's cookies often, so copied ones soon
stop working. On 24 December 2026 one of GitHub's machines got 3 of 10 test videos by itself
([the run](https://github.com/founden-bot/bulk-video-downloader/actions/workflows/measure.yml)).

Give the action a key, and the videos a site refuses come through
[Suprsonic's video download API](https://suprsonic.ai/apis/video-download?utm_source=download-video-action&utm_medium=readme).
The same machine then got 10 of 10.

The fixes you find for yt-dlp (another player client, a browser's fingerprint, PO tokens) are
[tried on GitHub's machines every Monday](https://github.com/founden-bot/yt-dlp-fixes-tested): look there before you spend an evening on one.

What arrives on Linux, Windows and macOS machines, site by site, and the ways to get the YouTube video with and without a key:
[Download a YouTube video in GitHub Actions](https://suprsonic.ai/articles/download-youtube-video-github-actions?utm_source=download-video-action&utm_medium=readme).

1. [Get a key](https://suprsonic.ai/get-api-key?utm_source=download-video-action&utm_medium=readme). It comes with 25 free
   credits, enough for 8 videos, and needs no card.
2. Save it in your repository: **Settings > Secrets and variables > Actions > New repository secret**, with the name
   `SUPRSONIC_API_KEY`.
3. Give it to the step:

```yaml
- uses: founden-bot/download-video-action@v1
  with:
    links: links.txt
    api-key: ${{ secrets.SUPRSONIC_API_KEY }}
```

| | |
|---|---|
| A video its site gives to GitHub's machine | nothing, the key is not used |
| A video through the key | 3 credits, whatever its length (up to 12 hours and 2 GB) |
| Its sound only | 2 credits |
| A video that does not arrive | nothing |

500 credits are $9 once, valid for 12 months: about 166 videos. 2,500 are $29: about 833
([prices](https://suprsonic.ai/plans?utm_source=download-video-action&utm_medium=readme)).

## Whole workflows

For a playlist that goes straight into an S3 or R2 bucket, use the
[YouTube to S3 action](https://github.com/founden-bot/youtube-to-s3#github-actions).
It checks the bucket on each run, so you can resume without keeping a cache on GitHub.

### Every new video of a channel, once a day

`archive` is the list of what earlier runs downloaded. The cache carries it from one run to the next, so each video is
downloaded, and paid for, once.

```yaml
name: New videos
on:
  schedule:
    - cron: "17 6 * * *"
  workflow_dispatch:

jobs:
  download:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/cache@v6
        with:
          path: downloaded.txt
          key: downloaded-${{ github.run_id }}
          restore-keys: downloaded-
      - id: videos
        uses: founden-bot/download-video-action@v1
        with:
          links: https://www.youtube.com/@NASA/shorts
          limit: 10
          archive: downloaded.txt
          api-key: ${{ secrets.SUPRSONIC_API_KEY }}
      - if: steps.videos.outputs.count != '0'
        uses: actions/upload-artifact@v7
        with:
          name: videos
          path: videos
```

### The sound of a list of videos, for a transcript or a dataset

```yaml
      - uses: actions/checkout@v7
      - id: sound
        uses: founden-bot/download-video-action@v1
        with:
          links: data/links.csv
          format: mp3
          folder: sound
          api-key: ${{ secrets.SUPRSONIC_API_KEY }}
      - run: python transcribe.py sound/*.mp3
```

### A test video for your player or your model

```yaml
      - uses: founden-bot/download-video-action@v1
        with:
          links: https://www.youtube.com/watch?v=aqz-KE-bpKQ
          quality: 360
          folder: tests/fixtures
          strict: true
```

## Inputs

| Input | |
|---|---|
| `links` | The links, one a line or in any text, or the path of a file with links in it (text, CSV, JSON). A playlist, a channel or a profile gives its videos. |
| `api-key` | A Suprsonic key, for the videos a site refuses. Left out, only what the sites give free is downloaded. |
| `folder` | Where they are saved. `videos` when left out. |
| `format` | `mp4` (default), `mp3` or `m4a`. |
| `quality` | `360`, `480`, `720`, `1080` (default) or `best`. |
| `limit` | At most this many videos of each playlist or channel, the newest first. |
| `archive` | A text file of the links already downloaded. They are skipped, and new ones are added. |
| `max-credits` | Use at most this many credits in this run. |
| `api-first` | `true` uses the key without trying the site first, which is faster. |
| `workers` | Videos at the same time. 4 when left out. |
| `strict` | `true` fails the step when any video did not arrive. Otherwise it fails only when none did, and the rest are warnings. |

## Outputs

| Output | |
|---|---|
| `folder` | The folder with the videos. |
| `files` | The saved files, a JSON list: `fromJSON(steps.videos.outputs.files)[0]` is the first. |
| `count`, `failed` | How many were saved, and how many were not. |
| `credits` | What the run used. |
| `report` | A CSV with one row a link: file, title, uploader, length, and why one failed. |

## Good to know

- Runs on Linux, macOS and Windows machines, and on your own runners. Your job's Python stays as it is.
- Private and members-only videos, and live streams that are still running, are not delivered.
- GitHub's machines are for work that belongs to the repository's project. For a large collection, run the same downloader on your
  own machine: [bulk-video-downloader](https://github.com/founden-bot/bulk-video-downloader) (`pip install bulk-video-downloader`).
- Download only what you have the right to. The sites' own terms apply to you.
- Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), and not affiliated with it, with GitHub or with the sites. Made by
  [Suprsonic](https://suprsonic.ai/?utm_source=download-video-action&utm_medium=readme); questions to support@suprsonic.ai or the
  [issues](https://github.com/founden-bot/download-video-action/issues).

MIT license.
