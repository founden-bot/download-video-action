"""The step's own work, with the downloads made up: python -m pytest"""

import csv
import json
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import run  # noqa: E402
from bulk_video_downloader import Video  # noqa: E402

A, B, C = (f"https://www.youtube.com/watch?v={name}" for name in ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"))


@pytest.fixture
def step(tmp_path, monkeypatch, capsys):
    """step({link: result}, LINKS=..., ...) runs the step in an empty folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SUPRSONIC_API_KEY", raising=False)

    def go(results, **given):
        asked = []

        def download(links, out, form, quality, **options):
            asked.append((list(links), options))
            for link in asked[-1][0]:
                video = Video(link, **results.get(link, {"status": "done", "source": "site"}))
                if video.status == "done":
                    path = os.path.abspath(os.path.join(out, f"{link[-3:]}.{form}"))
                    with open(path, "wb") as file:
                        file.write(b"0" * 1024)
                    video.files, video.size = [path], 1024
                yield video

        monkeypatch.setattr(run, "download", download)
        monkeypatch.setattr(run, "expand", lambda link, limit: [A, B, C][:limit] if "/@" in link else [link])
        for name in [name for name in os.environ if name.startswith("IN_")]:
            monkeypatch.delenv(name)
        for name, value in given.items():
            monkeypatch.setenv(f"IN_{name}", value)
        for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY"):
            monkeypatch.setenv(name, str(tmp_path / name))
            (tmp_path / name).write_text("")
        code = run.main()
        told = dict(re.findall(r"(\w+)<<\w+\n(.*)\n\w+", (tmp_path / "GITHUB_OUTPUT").read_text()))
        return code, told, capsys.readouterr().out, (tmp_path / "GITHUB_STEP_SUMMARY").read_text(), asked

    return go


def test_what_was_saved_is_an_output(step):
    code, told, _, summary, asked = step({B: {"status": "done", "source": "suprsonic", "credits": 3}}, LINKS=f"{A}\n{B}")
    assert code == 0
    assert json.loads(told["files"]) == ["videos/aaa.mp4", "videos/bbb.mp4"]
    assert (told["count"], told["failed"], told["credits"], told["folder"]) == ("2", "0", "3", "videos")
    assert "1 free, 1 with the key for 3 credits" in summary
    assert asked[0][1]["via"].startswith("download-video-action/")
    with open(told["report"], newline="") as file:
        assert [row["link"] for row in csv.DictReader(file)] == [A, B]


def test_links_from_a_file(step, tmp_path):
    (tmp_path / "list.csv").write_text(f"name,url\none,{A}\ntwo,{B}\n")
    assert step({}, LINKS="list.csv")[4][0][0] == [A, B]


def test_an_archive_leaves_only_what_is_new(step, tmp_path):
    channel = "https://www.youtube.com/@someone"
    assert step({}, LINKS=channel, LIMIT="2", ARCHIVE="state/done.txt")[4][0][0] == [A, B]
    code, told, said, _, asked = step({}, LINKS=channel, ARCHIVE="state/done.txt")
    assert (code, told["count"], asked[0][0]) == (0, "1", [C])
    code, told, said, _, asked = step({}, LINKS=channel, ARCHIVE="state/done.txt")
    assert (code, told["count"], told["files"], asked[0][0]) == (0, "0", "[]", [])
    assert "Nothing new" in said
    assert (tmp_path / "state/done.txt").read_text().split() == [A, B, C]


def test_a_video_that_did_not_arrive_is_not_in_the_archive(step, tmp_path):
    gone = {"status": "failed", "reason": "failed", "error": "aaaaaaaaaaa: Private video"}
    code, told, said, summary, _ = step({A: gone}, LINKS=f"{A} {B}", ARCHIVE="done.txt")
    assert (code, told["failed"]) == (0, "1") and "::warning::" in said and "Private video" in summary
    assert (tmp_path / "done.txt").read_text().split() == [B]


def test_it_fails_when_nothing_arrived_or_when_strict(step):
    gone = {"status": "failed", "reason": "failed", "error": "Private video"}
    assert step({A: gone}, LINKS=A)[0] == 1
    assert step({A: gone}, LINKS=f"{A} {B}", STRICT="true")[0] == 1


def test_without_a_key_it_says_how_to_get_the_rest(step):
    kept = {"status": "failed", "reason": "no_key", "error": "aaaaaaaaaaa: Sign in to confirm you're not a bot."}
    code, _, said, summary, _ = step({A: kept, B: kept}, LINKS=f"{A} {B}")
    assert code == 1 and "::error::" in said
    for text in (said, summary):
        assert "at most 6 credits" in text and "utm_source=download-video-action" in text
        assert "api-key: ${{ secrets.SUPRSONIC_API_KEY }}" in text


def test_without_credits_it_names_the_purchase(step, monkeypatch):
    kept = {"status": "failed", "reason": "no_credits", "error": "Sign in", "help_link": "https://suprsonic.ai/x"}
    monkeypatch.setattr(run, "account", lambda need: {"need": {"offer": {"url": "https://suprsonic.ai/pack", "price_usd": 9, "credits": 500}}})
    assert "$9 buys 500 credits once" in step({A: kept}, LINKS=A)[2]
    monkeypatch.setattr(run, "account", lambda need: {})
    assert "https://suprsonic.ai/x" in step({A: kept}, LINKS=A)[2]


@pytest.mark.parametrize("given", [{"LINKS": "nothing"}, {"LINKS": A, "FORMAT": "avi"}, {"LINKS": A, "QUALITY": "4k"}])
def test_a_wrong_input_is_named(step, given):
    code, told, said, _, _ = step({}, **given)
    assert (code, told) == (1, {}) and "::error::" in said


def test_a_title_cannot_break_the_table():
    assert run.cell("a | b\n<img> [x](y)") == r"a \| b \<img\> \[x\](y)"


def test_every_input_reaches_the_step():
    with open(os.path.join(os.path.dirname(run.__file__), "action.yml"), encoding="utf-8") as file:
        action = file.read()
    with open(run.__file__, encoding="utf-8") as file:
        code = file.read()
    names = re.findall(r"IN_([A-Z_]+): \$\{\{ inputs\.([a-z-]+) \}\}", action)
    assert names and all(name.lower().replace("_", "-") == given and f'"{name}"' in code for name, given in names)
    assert len(names) == len(re.findall(r"^  ([a-z-]+):$", action.split("outputs:")[0], re.M))
