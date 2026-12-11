#!/usr/bin/env python3
"""Open one deck in PowerPoint for Mac, save it as one kind, close it.

    python3 psave.py INPUT.pptx OUTPUT KIND OBS_DIR

KIND is presentation, template or show. Writes OBS_DIR/<output stem>-<kind>.json.
Refuses to start while PowerPoint has a presentation open. A prompt it does not
know stops it; nothing is clicked blindly.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

APP = "Microsoft PowerPoint"
FORMAT = {"presentation": "save as Open XML presentation",
          "template": "save as Open XML template",
          "show": "save as Open XML show"}


def osa(script: str, timeout=90) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "ERR: timeout"
    return r.stdout.strip() if r.returncode == 0 else "ERR: " + r.stderr.strip()


def windows() -> list[tuple[str, str]]:
    out = osa(f'''tell application "System Events" to tell process "{APP}"
set r to ""
repeat with w in windows
set r to r & (name of w as text) & "|" & (subrole of w as text) & linefeed
end repeat
return r
end tell''')
    return [tuple(line.split("|", 1)) for line in out.splitlines() if "|" in line]


def dialog_text() -> str:
    return osa(f'''tell application "System Events" to tell process "{APP}"
set r to ""
repeat with w in windows
if (subrole of w as text) is "AXDialog" or (count of sheets of w) > 0 then
set target to w
if (count of sheets of w) > 0 then set target to sheet 1 of w
repeat with t in (static texts of target)
set r to r & (value of t as text) & " "
end repeat
repeat with b in (buttons of target)
set r to r & "[" & (name of b as text) & "] "
end repeat
end if
end repeat
return r
end tell''')


def presentations() -> list[str]:
    out = osa(f'tell application "{APP}" to get name of presentations')
    return [] if out in ("", "missing value") or out.startswith("ERR") else [d.strip() for d in out.split(",")]


def running() -> bool:
    return subprocess.run(["pgrep", "-x", APP], capture_output=True).returncode == 0


def main_content_type(path: Path) -> str | None:
    try:
        ct = zipfile.ZipFile(path).read("[Content_Types].xml").decode("utf-8", "replace")
    except Exception as error:
        return f"unreadable: {error!r}"[:120]
    found = re.findall(r'ContentType="([^"]*presentationml\.[a-z]+\.main\+xml)"', ct)
    return found[0] if len(found) == 1 else json.dumps(found)


def main() -> int:
    source, output, kind, obs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
    obs.mkdir(parents=True, exist_ok=True)
    rec: dict = {"input": source.name, "output": output.name, "kind": kind, "prompts": [], "save_attempts": [],
                 "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    target = obs / f"{output.stem}-{kind}.json"

    def finish(code: int) -> int:
        rec["presentations_left_open"] = presentations() if running() else []
        target.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(rec, ensure_ascii=False)[:1100])
        return code

    if running() and presentations():
        rec["refused"] = f"PowerPoint has presentations open: {presentations()}"
        return finish(3)
    if output.exists():
        rec["refused"] = "output exists"
        return finish(3)
    subprocess.run(["open", "-a", APP, str(source)])
    deadline = time.time() + 60
    opened = False
    while time.time() < deadline:
        time.sleep(2)
        text = dialog_text()
        if text and not text.startswith("ERR") and text.strip():
            rec["prompts"].append({"text": text, "choice": "none (stopped)"})
            return finish(5)
        if source.name in presentations():
            opened = True
            break
    rec["opened"] = opened
    if not opened:
        rec["windows"] = windows()
        return finish(6)
    time.sleep(2)
    spellings = [f'"{output}"', f'(POSIX file "{output}")']
    saved = False
    for spelling in spellings:
        result = osa(f'tell application "{APP}" to save active presentation in {spelling} as {FORMAT[kind]}')
        time.sleep(3)
        text = dialog_text()
        rec["save_attempts"].append({"in": spelling.replace(str(output), "OUTPUT"), "result": result,
                                     "file_written": output.exists(), "dialog": text if text.strip() else ""})
        if text.strip() and not text.startswith("ERR"):
            rec["prompts"].append({"text": text, "choice": "none (stopped)"})
            return finish(5)
        if output.exists():
            saved = True
            break
    rec["saved"] = saved
    rec["presentations_after_save"] = presentations()
    close = osa(f'tell application "{APP}" to close active presentation saving no')
    if close.startswith("ERR"):
        rec["close_fallback"] = close
        close = osa(f'tell application "{APP}" to close active presentation')
    rec["close_result"] = close
    time.sleep(2)
    text = dialog_text()
    if text.strip() and not text.startswith("ERR"):
        rec["prompts"].append({"text": text, "choice": "none (stopped)"})
        return finish(5)
    if saved:
        data = output.read_bytes()
        rec["sha256"] = hashlib.sha256(data).hexdigest()
        rec["size"] = len(data)
        rec["main_content_type"] = main_content_type(output)
    code = finish(0 if saved else 7)
    return code if not rec["presentations_left_open"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
