"""What demo/worker.js does once the checker is installed, in Python.

`run` follows the worker with the very Python it passes to Pyodide: the
installed version, the bridge, Doctor, `__version__`, then one `dispatch` per
request, from a directory laid out like the worker's. The browser demo tests
call it in their own process, on the checkout.

Run as a script it does the same in a process of its own, for the checker
that PYTHONPATH puts first: the release the public demo pins. There it also
puts every request to the bridge as that release shipped it, so that the two
bridges can be compared answer by answer:

    python demo_worker.py SPEC.json
"""
from __future__ import annotations

import ast
import importlib.metadata
import json
import os
import re
import runpy
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

#: What a request's files can hold, by the name a case gives it.
EXAMPLES = {"clean": "base.docx", "edited": "agreement.docx", "deck": "deck.pptx"}
BROKEN = b"not a ZIP"


def worker_python(demo: Path) -> list[str]:
    """The Python that worker.js runs with `py.runPython`, in file order."""
    worker = (demo / "worker.js").read_text(encoding="utf-8")
    # A JavaScript string in either quote; these read the same as Python ones.
    literal = "|".join(rf"{quote}(?:[^{quote}\\]|\\.)*{quote}" for quote in "\"'")
    return [ast.literal_eval(code)
            for code in re.findall(rf"py\.runPython\(({literal})\)", worker)]


def run_python(code: str, namespace: dict[str, Any]) -> Any:
    """`py.runPython`: run `code`, return the value of its last expression."""
    *body, last = ast.parse(code).body
    exec(compile(ast.Module(body, type_ignores=[]), "<worker.js>", "exec"), namespace)
    if isinstance(last, ast.Expr):
        return eval(compile(ast.Expression(last.value), "<worker.js>", "eval"), namespace)
    exec(compile(ast.Module([last], type_ignores=[]), "<worker.js>", "exec"), namespace)
    return None


def _lay_out(work: Path, demo: Path, files: list[dict[str, Any]]) -> str | None:
    """Give a case its files. Returns why it cannot be done here, if it cannot."""
    for child in work.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    for directory in ("input", "source"):
        (work / directory).mkdir()
    try:
        for file in files:
            path = work / file["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if "link" in file:
                path.symlink_to(file["link"])
            elif file["holds"] == "directory":
                path.mkdir()
            else:
                holds = file["holds"]
                path.write_bytes(BROKEN if holds == "broken"
                                 else (demo / "examples" / EXAMPLES[holds]).read_bytes())
            if file.get("unreadable"):
                path.chmod(0)
                try:
                    path.read_bytes()
                except OSError:
                    continue
                path.chmod(0o600)  # or Windows would not let the next case remove it
                return "this user reads a file whatever its permissions"
    except (OSError, NotImplementedError) as error:
        return f"{file['path']!r} cannot be made here: {error}"
    return None


def _answer(ask: Callable[[], str]) -> dict[str, Any]:
    """One answer of a bridge, or what it raised instead."""
    try:
        return {"result": json.loads(ask())}
    except (Exception, SystemExit) as error:
        return {"raised": f"{type(error).__name__}: {error}"}


def run(demo: Path, work: Path, cases: list[dict[str, Any]],
        released_bridge: Path | None = None) -> dict[str, Any]:
    """Start as the worker does, then put every case to the bridge, with and
    without coverage. With `released_bridge`, to that bridge as well.

    A case is `{"id", "path", "source"?, "files"}`; a file is `{"path",
    "holds"}` with a key of EXAMPLES, "broken" or "directory", or `{"path",
    "link"}`, and may be "unreadable". Paths are relative to `work`, the
    worker's /work.
    """
    import ooxml_integrity

    installed, version, doctor, request = worker_python(demo)
    work.mkdir(parents=True, exist_ok=True)
    before = os.getcwd()
    os.chdir(work)                                     # py.FS.chdir("/work")
    try:
        py: dict[str, Any] = {"__name__": "__main__"}
        installed_version = run_python(installed, py)
        run_python((demo / "bridge.py").read_text(encoding="utf-8"), py)
        started = json.loads(run_python(doctor, py))
        startup = {
            "package": str(Path(ooxml_integrity.__file__).resolve().parent),
            "distribution": str(Path(
                importlib.metadata.distribution("ooxml-integrity").locate_file("")
            ).resolve()),
            "installed": installed_version,
            "version": run_python(version, py),
            "verify": py.get("verify") is not None,
            "doctor": {"exit_code": started["exit_code"], "human": started["human"],
                       "status": started["json"]["status"]},
        }
        released = runpy.run_path(str(released_bridge)) if released_bridge else None

        answers: dict[str, Any] = {}
        for case in cases:
            refused = _lay_out(work, demo, case["files"])
            if refused:
                answers[case["id"]] = {"skipped": refused}
                continue
            answers[case["id"]] = {}
            for coverage in (True, False):
                message = {"action": "check", "coverage": coverage, "path": case["path"]}
                if case.get("source"):
                    message["source"] = case["source"]
                asked = json.dumps(message)
                py["_demo_request"] = asked
                try:
                    answer = {"worker": _answer(lambda: run_python(request, py))}
                finally:
                    del py["_demo_request"]
                if released is not None:
                    answer["released"] = _answer(lambda: released["dispatch"](asked))
                answers[case["id"]]["coverage" if coverage else "no-coverage"] = answer
            # Later requests name their files from the same directory.
            if not Path.cwd().samefile(work):
                raise RuntimeError(f"{case['id']} left the worker in {Path.cwd()}")
        return {"startup": startup, "answers": answers}
    finally:
        os.chdir(before)


def main(spec_path: str) -> None:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    demo = Path(spec["demo"])
    from ooxml_integrity import fonts

    # As in the browser: only the bundled fonts, no system fonts or fc-match.
    fonts.FONT_DIRS = (demo / "fonts",)
    fonts._fc_match = lambda *args: None
    results = run(demo, Path(spec["work"]), spec["cases"], Path(spec["released_bridge"]))
    Path(spec["results"]).write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
