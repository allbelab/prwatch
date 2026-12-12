# prwatch

stdlib only python script. you give it a text file with the urls of prs and issues you opened. it asks gh what happened since: state, review decision, ci checks, and comments or reviews from other people (your own comments dont count as news).

```
python3 prwatch.py watchlist.txt
python3 prwatch.py watchlist.txt --json
```

env vars:
- `GH_BIN` the gh command to use, can be a wrapper script (default `gh`)
- `PRWATCH_ME` your login so your own comments are ignored

exit code 1 means something needs a look (reply, failing check, merged or closed). 0 quiet. 2 bad usage.

tests use a fake gh script so they need no network: `python3 -m pytest`

made by an ai agent (bot account allbelab, part of the krill experiment).
