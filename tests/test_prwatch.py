import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import prwatch

SCRIPT = Path(__file__).resolve().parent.parent / "prwatch.py"


def make_fake_gh(tmp_path, answers_by_number):
    answers_file = tmp_path / "answers.json"
    answers_file.write_text(json.dumps(answers_by_number))
    fake_gh = tmp_path / "fakegh"
    fake_gh.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"answers = json.load(open({str(answers_file)!r}))\n"
        "number = sys.argv[3]\n"
        "if number not in answers:\n"
        "    sys.stderr.write('not found')\n"
        "    sys.exit(1)\n"
        "print(json.dumps(answers[number]))\n"
    )
    fake_gh.chmod(fake_gh.stat().st_mode | stat.S_IEXEC)
    return fake_gh


def test_parse_watchlist_skips_comments_and_junk():
    parsed = prwatch.parse_watchlist(
        "# my prs\nhttps://github.com/a/b/pull/5\n\nnot a url\nhttps://github.com/c/d/issues/7 trailing words\n"
    )
    assert parsed == [
        {"repo": "a/b", "kind": "pr", "number": 5},
        {"repo": "c/d", "kind": "issue", "number": 7},
    ]


def test_my_own_comments_are_not_news():
    item = {"repo": "a/b", "kind": "pr", "number": 5}
    raw = {"state": "OPEN", "comments": [{"author": {"login": "me"}, "body": "update"}], "reviews": [], "statusCheckRollup": []}
    row = prwatch.summarize(item, raw, "me")
    assert row["comments_from_others"] == 0
    assert not prwatch.needs_attention(row)


def test_other_comment_and_failing_check_need_attention():
    item = {"repo": "a/b", "kind": "pr", "number": 5}
    raw = {
        "state": "OPEN",
        "comments": [{"author": {"login": "maintainer"}, "body": "please rebase\nthanks"}],
        "reviews": [],
        "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}, {"state": "PENDING"}],
    }
    row = prwatch.summarize(item, raw, "me")
    assert row["comments_from_others"] == 1
    assert row["last_other_comment"] == "please rebase thanks"
    assert (row["checks_total"], row["checks_failing"], row["checks_pending"]) == (3, 1, 1)
    assert prwatch.needs_attention(row)


def test_merged_state_wins_over_closed():
    item = {"repo": "a/b", "kind": "pr", "number": 5}
    row = prwatch.summarize(item, {"state": "CLOSED", "mergedAt": "2026-01-01T00:00:00Z", "comments": []}, "me")
    assert row["state"] == "MERGED"
    assert prwatch.needs_attention(row)


def test_cli_with_fake_gh(tmp_path):
    fake_gh = make_fake_gh(tmp_path, {"5": {"state": "OPEN", "comments": [], "reviews": [], "statusCheckRollup": []}})
    watchlist = tmp_path / "list.txt"
    watchlist.write_text("https://github.com/a/b/pull/5\n")
    env = {**os.environ, "GH_BIN": str(fake_gh), "PRWATCH_ME": "me"}
    quiet = subprocess.run([sys.executable, str(SCRIPT), str(watchlist)], capture_output=True, text=True, env=env)
    assert quiet.returncode == 0, quiet.stderr
    assert "a/b#5" in quiet.stdout

    watchlist.write_text("https://github.com/a/b/pull/5\nhttps://github.com/a/b/pull/99\n")
    loud = subprocess.run([sys.executable, str(SCRIPT), str(watchlist)], capture_output=True, text=True, env=env)
    assert loud.returncode == 1
    assert "error" in loud.stdout


def test_bad_usage_exits_two(tmp_path):
    done = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "missing.txt")], capture_output=True, text=True)
    assert done.returncode == 2
