"""Append a timestamped marker / verbatim operator observation to a hardware session's markers file.
Used during guided sessions so observations are recorded as given (never inferred from logs).

Usage: python tools/hw/mark.py <session dir> <label> "<verbatim text>"
"""
import datetime as dt
import json
import pathlib
import sys

d = pathlib.Path(sys.argv[1])
d.mkdir(parents=True, exist_ok=True)
rec = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), "label": sys.argv[2],
       "text": sys.argv[3] if len(sys.argv) > 3 else ""}
with open(d / "markers.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(json.dumps(rec, ensure_ascii=False))
