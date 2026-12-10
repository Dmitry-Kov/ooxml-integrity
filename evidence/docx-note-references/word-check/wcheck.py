#!/usr/bin/env python3
"""Open one file in Word for Mac, record its notes, close it without saving.

    python3 wcheck.py FILE LABEL OBS_DIR

Writes OBS_DIR/LABEL.json. Adapted from evidence/fix-repairs/word-check/wcheck.py.
Prompts: an "unreadable content" prompt is answered No; a following error is
dismissed with OK; Adobe PDFMaker's VBA run-time error (environment) with Return.
Refuses to start while Word has any document open. Nothing is saved.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

H = Path(__file__).resolve().parent
RS, FS = chr(30), chr(31)


def osa(script: str, timeout=60) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "ERR: timeout"
    return r.stdout.strip() if r.returncode == 0 else "ERR: " + r.stderr.strip()


def windows() -> list[tuple[str, str]]:
    out = osa('''tell application "System Events" to tell process "Microsoft Word"
set r to ""
repeat with w in windows
set r to r & (name of w as text) & "|" & (subrole of w as text) & linefeed
end repeat
return r
end tell''')
    return [tuple(line.split("|", 1)) for line in out.splitlines() if "|" in line]


def dialog_text() -> str:
    return osa('''tell application "System Events" to tell process "Microsoft Word"
set d to first window whose subrole is "AXDialog"
set r to ""
repeat with t in (static texts of d)
set r to r & (value of t as text) & " "
end repeat
repeat with b in (buttons of d)
set r to r & "[" & (name of b as text) & "] "
end repeat
return r
end tell''')


def click(button: str) -> None:
    osa(f'tell application "System Events" to tell process "Microsoft Word" to click button "{button}" '
        'of (first window whose subrole is "AXDialog")')


def dismiss_vba() -> int:
    n = 0
    while any(w[0] == "Visual Basic for Applications" for w in windows()):
        osa('''tell application "Microsoft Word" to activate
tell application "System Events" to tell process "Microsoft Word"
perform action "AXRaise" of window "Visual Basic for Applications"
key code 36
end tell''')
        n += 1
        time.sleep(1.5)
        if n > 6:
            break
    return n


def docs() -> list[str]:
    out = osa('tell application "Microsoft Word" to get name of documents')
    return [] if out in ("", "missing value") or out.startswith("ERR") else [d.strip() for d in out.split(",")]


def settle(rec: dict, seconds=30) -> None:
    """Handle prompts until the document is open (or Word gave up)."""
    name = rec["file"]
    deadline = time.time() + seconds
    quiet = 0
    while time.time() < deadline:
        ws = windows()
        if any(s == "AXDialog" for _, s in ws):
            text = dialog_text()
            if "[No]" in text:
                rec["prompts"].append({"text": text, "choice": "No"})
                click("No")
            elif "[OK]" in text:
                rec["prompts"].append({"text": text, "choice": "OK"})
                click("OK")
            else:
                rec["prompts"].append({"text": text, "choice": "none (unhandled)"})
                return
            time.sleep(2)
            deadline = max(deadline, time.time() + 8)
            quiet = 0
            continue
        if any(n == "Visual Basic for Applications" for n, _ in ws):
            rec["vba_dismissed"] += dismiss_vba()
            continue
        if name in docs():
            quiet += 1
            if quiet >= 3:
                return
        time.sleep(1)


def read_model(expected_name: str) -> dict:
    try:
        out = subprocess.run(["osascript", str(H / "wread.applescript")], capture_output=True,
                             text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"model_error": "timeout"}
    if out.returncode != 0:
        return {"model_error": out.stderr.strip()}
    model: dict = {"footnotes": [], "endnotes": []}
    for record in out.stdout.rstrip("\n").split(RS):
        f = record.split(FS)
        if f[0] == "DOC":
            model["active_document"] = f[1]
        elif f[0] == "FOOTNOTES":
            model["footnote_count"] = int(f[1])
        elif f[0] == "ENDNOTES":
            model["endnote_count"] = int(f[1])
        elif f[0] == "FOOTNOTE":
            model["footnotes"].append(f[2])
        elif f[0] == "ENDNOTE":
            model["endnotes"].append(f[2])
    if model.get("active_document") != expected_name:
        return {"model_error": f"active document is {model.get('active_document')!r}"}
    return model


def main() -> int:
    path, label, obs = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3])
    obs.mkdir(parents=True, exist_ok=True)
    already = docs()
    if already:
        print(f"refusing: Word has documents open: {already}")
        return 3
    rec = {"label": label, "file": path.name, "prompts": [], "vba_dismissed": 0,
           "opened_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    subprocess.run(["open", "-a", "Microsoft Word", str(path)])
    time.sleep(4)
    settle(rec)
    rec["opened"] = path.name in docs()
    if rec["opened"]:
        rec.update(read_model(path.name))
        if "model_error" not in rec:
            osa('tell application "Microsoft Word" to close active document saving no')
            time.sleep(2)
            rec["vba_dismissed_on_close"] = dismiss_vba()
        rec["closed"] = path.name not in docs()
    rec["documents_left_open"] = docs()
    (obs / f"{label}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False)[:900])
    return 0 if not rec["documents_left_open"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
