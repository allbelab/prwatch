# prwatch: one screen status for the prs and issues you opened on other peoples repos
# give it a text file with one url per line (pr or issue urls, # starts a comment line)
# it asks gh (or whatever GH_BIN points to, so you can use a wrapper) for state reviews checks comments
# usage: python3 prwatch.py watchlist.txt [--json]
# comments from you dont count as news, only other people talking to you

import json
import os
import re
import subprocess
import sys

URL_PATTERN = re.compile(r"https?://github\.com/([^/\s]+)/([^/\s]+)/(pull|issues)/(\d+)")


def parse_watchlist(file_text):
    parsed_items = []
    for raw_line in file_text.splitlines():
        line_text = raw_line.strip()
        if not line_text or line_text.startswith("#"):
            continue
        found = URL_PATTERN.search(line_text)
        if not found:
            continue
        owner, repo, kind, number = found.groups()
        parsed_items.append({"repo": f"{owner}/{repo}", "kind": "pr" if kind == "pull" else "issue", "number": int(number)})
    return parsed_items


def ask_gh(gh_command, kind, repo, number):
    wanted_fields = "state,comments"
    if kind == "pr":
        wanted_fields += ",reviewDecision,reviews,statusCheckRollup,mergedAt"
    finished = subprocess.run(
        [*gh_command, kind, "view", str(number), "-R", repo, "--json", wanted_fields],
        capture_output=True, text=True, timeout=60,
    )
    if finished.returncode != 0:
        return {"error": finished.stderr.strip()[:200] or "gh failed"}
    return json.loads(finished.stdout)


def summarize(item, raw_data, my_login):
    if "error" in raw_data:
        return {**item, "error": raw_data["error"]}
    other_comments = [c for c in raw_data.get("comments", []) if (c.get("author") or {}).get("login") != my_login]
    other_reviews = [r for r in raw_data.get("reviews", []) if (r.get("author") or {}).get("login") != my_login]
    check_results = [(c.get("conclusion") or c.get("state") or "").upper() for c in raw_data.get("statusCheckRollup") or []]
    failing_checks = sum(1 for result in check_results if result in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED"))
    pending_checks = sum(1 for result in check_results if result in ("", "PENDING", "IN_PROGRESS", "QUEUED"))
    state = "MERGED" if raw_data.get("mergedAt") else raw_data.get("state", "?")
    return {
        **item,
        "state": state,
        "review_decision": raw_data.get("reviewDecision") or "",
        "checks_total": len(check_results),
        "checks_failing": failing_checks,
        "checks_pending": pending_checks,
        "comments_from_others": len(other_comments),
        "reviews_from_others": len(other_reviews),
        "last_other_comment": (other_comments[-1].get("body", "").strip().replace("\n", " ")[:100] if other_comments else ""),
    }


def needs_attention(row):
    if "error" in row:
        return True
    return bool(row["comments_from_others"] or row["reviews_from_others"] or row["checks_failing"]
                or row["state"] in ("MERGED", "CLOSED") or row["review_decision"] == "CHANGES_REQUESTED")


def render_table(rows):
    lines = []
    for row in rows:
        label = f"{row['repo']}#{row['number']}"
        if "error" in row:
            lines.append(f"!! {label}  error: {row['error']}")
            continue
        mark = "!!" if needs_attention(row) else "  "
        checks_text = f"checks {row['checks_total'] - row['checks_failing'] - row['checks_pending']}/{row['checks_total']} ok"
        if row["checks_failing"]:
            checks_text += f", {row['checks_failing']} FAILING"
        lines.append(f"{mark} {label:45} {row['state']:7} {row['review_decision'] or '-':18} {checks_text if row['kind'] == 'pr' else ''}")
        if row["comments_from_others"] or row["reviews_from_others"]:
            lines.append(f"     {row['comments_from_others']} comments, {row['reviews_from_others']} reviews from others. last: {row['last_other_comment']}")
    return "\n".join(lines)


def main(argv):
    wants_json = "--json" in argv
    path_args = [arg for arg in argv[1:] if not arg.startswith("--")]
    if len(path_args) != 1 or not os.path.isfile(path_args[0]):
        print("usage: prwatch.py watchlist.txt [--json]", file=sys.stderr)
        return 2
    gh_command = os.environ.get("GH_BIN", "gh").split()
    my_login = os.environ.get("PRWATCH_ME", "")
    with open(path_args[0]) as watchlist_file:
        items = parse_watchlist(watchlist_file.read())
    rows = [summarize(item, ask_gh(gh_command, item["kind"], item["repo"], item["number"]), my_login) for item in items]
    if wants_json:
        print(json.dumps(rows, indent=2))
    else:
        print(render_table(rows))
    return 1 if any(needs_attention(row) for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
