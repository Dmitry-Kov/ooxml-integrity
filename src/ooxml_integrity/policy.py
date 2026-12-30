"""Config, suppressions and baseline: the part that makes this deployable.

Everything else in this package answers "what is wrong with this file". This
module answers the question a person hits ten minutes after adding the check to
a real repository: *how do I turn off the one rule that does not apply to us,
without turning off the tool?*

Three mechanisms, in order of how blunt they are, plus a fourth for changes
that were asked for.

**Severity overrides.** A rule can be lowered, raised, or set to `off`. Use it
when a rule is systematically wrong for a project - the usual case is `PPT006`
(overlapping shapes) in decks where shapes overlap by design.

**Ignores.** A rule off for a path glob, with a reason. Narrower than an
override, and the reason is required, because a suppression whose justification
lives in someone's memory is a suppression nobody can review later.

**Baseline.** A snapshot of what a repository already reports, so the check
fails only on what is *new*. This is what lets an existing project adopt the
tool at all: nobody fixes two hundred findings before they can gate the next
commit.

**Expectations** (`expect.py`). A change the edit was asked to make - accepting
a named revision, rewriting a header - declared with a reason. A matching
finding is reported as expected; an expectation that matches nothing fails the
run (`EXP001`), so unlike a baseline it can never only hide.

The three are deliberately separate. An override says "this rule is wrong for
us", an ignore says "this rule is wrong here", and a baseline says "we know, not
today". Collapsing them into one switch loses which of the three someone meant.

Findings themselves are never altered by policy - `check()` and `compare()` stay
pure and keep reporting what they see. Policy is applied afterwards, so a JSON
or SARIF report can carry the suppressed findings too, marked as suppressed,
rather than pretending they were never there.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import math
import os
from dataclasses import dataclass, field, replace
from datetime import date, time
from glob import escape as escape_glob
from pathlib import Path
from typing import Any, Container, Iterable, cast

from .archive import ArchiveLimits
from .expect import Expectation
from .finding import Finding, Severity
from .introduced import UNCHECKED

#: File names looked for, in order, when no config is given explicitly. The
#: `.docx-integrity.toml` spelling is the name this project shipped under before
#: it also checked decks; it is still read, because a rename on our side is not
#: a reason for someone else's config to stop working.
CONFIG_NAMES = (".ooxml-integrity.toml", ".docx-integrity.toml", "pyproject.toml")

#: Where a baseline is written by default.
DEFAULT_BASELINE = ".ooxml-integrity-baseline.json"

#: Version 4 distinguishes partial and total construct and body losses.
BASELINE_VERSION = 4

#: Tables read out of pyproject.toml, in order. Same reasoning as above.
PYPROJECT_TABLES = (("tool", "ooxml-integrity"), ("tool", "docx-integrity"))

#: `off` is not a Severity: it means the finding is dropped, not downgraded.
OFF = "off"

ARCHIVE_CONFIG_KEYS = {
    "max-entries": "max_entries",
    "max-archive-bytes": "max_archive_bytes",
    "max-directory-bytes": "max_directory_bytes",
    "max-total-expanded-bytes": "max_total_expanded_bytes",
    "max-entry-expanded-bytes": "max_entry_expanded_bytes",
    "max-compression-ratio": "max_compression_ratio",
}


def _load_toml(path: Path) -> dict[str, Any]:
    try:
        import tomllib  # Python 3.11+
    except ModuleNotFoundError:  # pragma: no cover - exercised on 3.9/3.10
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ModuleNotFoundError:
            raise ConfigError(
                f"{path} needs a TOML parser on Python < 3.11. "
                "Install it with: pip install tomli"
            ) from None
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except UnicodeDecodeError:
        raise ConfigError(f"{path} is not UTF-8 text, as TOML requires") from None
    except (ValueError, RecursionError) as e:
        # The parser also raises plain ValueError for overlong integers.
        raise ConfigError(f"{path} is not valid TOML: {e}") from None
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except OSError as e:
        raise ConfigError(f"cannot read config file {path}: {e.strerror or e}") from None


class ConfigError(Exception):
    """A config file that cannot be honoured. Never guessed around."""


@dataclass(frozen=True)
class Ignore:
    code: str
    path: str = "**"
    reason: str = ""

    def covers(self, code: str, file: str) -> bool:
        if self.code != code and self.code != "*":
            return False
        return _match(file, self.path)


def _segments(path: str) -> list[str]:
    """A path's segments. Backslashes separate too, so a config written on
    Windows reads the same on Linux; a leading "/" or "./" anchors nothing."""
    return [s for s in str(path).replace("\\", "/").replace(os.sep, "/").split("/")
            if s not in ("", ".")]


def _match(file: str, pattern: str) -> bool:
    """Glob match on a posix-style relative path, segment by segment.

    `fnmatch` alone treats `*` as crossing directory separators, which makes
    `decks/*.pptx` match `decks/a/b.pptx` - surprising in a config file where
    people expect shell semantics. So `*`, `?` and `[...]` match within one
    segment, and `**` as a whole segment matches any number of segments,
    including none: `out/**/accepted/*.docx` covers `out/accepted/a.docx` and
    `out/x/y/accepted/a.docx`, not `out/a/accepted/nested/a.docx`. A pattern
    ending in "/", or in `/**`, means everything under it, not the directory
    itself; `*` alone means every file, as it did before `*` kept to one
    segment.
    """
    p = pattern.replace("\\", "/").replace(os.sep, "/")
    # a bare directory prefix means everything under it
    if p.endswith("/"):
        p += "**"
    names, globs = _segments(file), _segments(p)
    if globs in (["*"], ["**"]):
        return True
    # The numbers of leading names the globs read so far can cover.
    reach = {0}
    for i, glob in enumerate(globs):
        if glob == "**":
            last = i == len(globs) - 1
            reach = set(range(min(reach) + last, len(names) + 1))
        else:
            reach = {n + 1 for n in reach
                     if n < len(names) and fnmatch.fnmatch(names[n], glob)}
        if not reach:
            return False
    return len(names) in reach


def _parent_steps(path: Path) -> Path:
    """Resolve through the last '..', keeping later names even if they are links."""
    if ".." not in path.parts:
        return path
    if path.drive:
        # Windows normalises '..' before following links. Keep the drive
        # letter here, since resolve() can replace it with a UNC share.
        return Path(os.path.normpath(path))
    split = len(path.parts) - path.parts[::-1].index("..")
    return Path(*path.parts[:split]).resolve().joinpath(*path.parts[split:])


def _at_base(path: Path, base: Path) -> Path:
    """Recognise another name for the base directory, e.g. /tmp on macOS."""
    if path.is_relative_to(base) or path.drive.lower() != base.drive.lower():
        return path
    try:
        directory = base.stat()
    except OSError:
        return path
    for parent in path.parents:
        try:
            if os.path.samestat(parent.stat(), directory):
                return base / path.relative_to(parent)
        except OSError:
            continue
    return path


def _file_expectations(file: Path, rules: list[Expectation]) -> list[Expectation]:
    """Scope disk inputs without changing ignore, baseline or display paths."""
    if all(e.path in ("*", "**") for e in rules):
        return rules
    cwd = Path.cwd()
    path = _parent_steps(cwd / file)
    local = _at_base(path, cwd)

    def applies(pattern: str) -> bool:
        pattern = pattern.replace("\\", "/")
        if pattern.endswith("/"):
            pattern += "**"
        if pattern in ("*", "**"):
            return True
        glob_path = Path(pattern)
        parts = glob_path.parts
        # A literal directory can have aliases. Keep wildcards out of
        # filesystem lookups, and never fold a wildcard away against '..'.
        split = next((i for i, part in enumerate(parts[:-1])
                      if any(c in part for c in "*?[")), len(parts) - 1)
        if ".." in parts[split:]:
            return _match(str(file), pattern)
        if pattern.startswith("**/"):
            return _match(str(path), pattern) or _match(str(local), pattern)

        prefix = cwd / Path(*parts[:split])
        if prefix.drive.lower() != path.drive.lower():
            return False
        prefix = _parent_steps(prefix)
        target = _at_base(path, prefix) if glob_path.is_absolute() else local
        if prefix.parent == prefix and parts[split:] == ("*",):
            # _match treats a bare '*' as universal, even after a leading '/'.
            return target.parent == prefix
        anchored = os.path.join(escape_glob(str(prefix)), *parts[split:])
        return _match(str(target), anchored)

    return [e for e in rules if applies(e.path)]


@dataclass
class Policy:
    """What a project has decided about the rules."""

    fail_on: Severity = Severity.ERROR
    severity: dict[str, str] = field(default_factory=dict)
    ignores: list[Ignore] = field(default_factory=list)
    source: str = ""
    archive: ArchiveLimits = field(default_factory=ArchiveLimits)
    expectations: list[Expectation] = field(default_factory=list)

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, explicit: str | os.PathLike | None = None,
             start: str | os.PathLike = ".") -> "Policy":
        """Read config from `explicit`, or find one by walking up from `start`.

        A path given explicitly must exist: silently falling back to defaults
        when someone points at a config that is not there is how a project ends
        up thinking a rule is off when it is on.
        """
        if explicit is not None:
            # None only comes back when the file is not required.
            return cast("Policy", cls._from_file(Path(explicit)))

        here = Path(start).resolve()
        for d in (here, *here.parents):
            for name in CONFIG_NAMES:
                p = d / name
                if p.is_file():
                    got = cls._from_file(p, required=False)
                    if got is not None:
                        return got
        return cls()

    @classmethod
    def _from_file(cls, path: Path, required: bool = True) -> "Policy | None":
        raw = _load_toml(path)
        data = raw
        if path.name == "pyproject.toml":
            data = {}
            for table in PYPROJECT_TABLES:
                node = raw
                for key in table:
                    node = node.get(key, {}) if isinstance(node, dict) else {}
                if node:
                    if not isinstance(node, dict):
                        raise ConfigError(
                            f"{path}: [{'.'.join(table)}] must be a table")
                    data = node
                    break
            if not data:
                if required:
                    raise ConfigError(
                        f"{path} has no [tool.ooxml-integrity] section")
                return None
        return cls._from_dict(data, source=str(path))

    @classmethod
    def _from_dict(cls, data: dict[str, Any], source: str = "") -> "Policy":
        expected = {"fail-on", "fail_on", "severity", "ignore", "archive", "expect"}
        unknown = set(data) - expected
        if unknown:
            raise ConfigError(
                f"unknown key(s) in config: {', '.join(sorted(unknown))}. "
                "Expected: fail-on, severity, ignore, archive, expect"
            )
        raw = data.get("fail-on", data.get("fail_on", "error"))
        try:
            fail_on = Severity.parse(str(raw))
        except ValueError as e:
            raise ConfigError(f"fail-on: {e}") from None

        severity = data.get("severity") or {}
        if not isinstance(severity, dict):
            raise ConfigError(
                'severity must be a table of rule codes, such as CMT005 = "warn"')
        for key in ("ignore", "expect"):
            if not isinstance(data.get(key) or [], list):
                raise ConfigError(f"{key} must be an array of tables, [[{key}]]")

        sev = {}
        for code, value in severity.items():
            v = str(value).strip().lower()
            if v != OFF:
                try:
                    Severity.parse(v)
                except ValueError as e:
                    raise ConfigError(f"severity.{code}: {e} (or 'off')") from None
            sev[code.upper()] = v

        ignores = []
        for i, entry in enumerate(data.get("ignore") or []):
            if not isinstance(entry, dict) or "code" not in entry:
                raise ConfigError(
                    f"ignore[{i}] needs at least a 'code' key")
            # In particular, a misspelt path must not default to all files.
            extra_keys = set(entry) - {"code", "reason", "path"}
            if extra_keys:
                raise ConfigError(
                    f"ignore[{i}] has unknown key(s): {', '.join(sorted(extra_keys))}. "
                    "Expected: code, reason, path")
            for key, value in entry.items():
                if not isinstance(value, str) or not value.strip():
                    raise ConfigError(f"ignore[{i}].{key} must be a nonempty string")
            reason = entry.get("reason", "").strip()
            if not reason:
                raise ConfigError(
                    f"ignore[{i}] ({entry['code']}) has no 'reason'. A "
                    "suppression without a written reason cannot be reviewed "
                    "later, so it is not accepted."
                )
            ignores.append(Ignore(code=entry["code"].upper(),
                                  path=entry.get("path", "**"),
                                  reason=reason))

        expectations = []
        for i, entry in enumerate(data.get("expect") or []):
            if not isinstance(entry, dict) or "code" not in entry:
                raise ConfigError(f"expect[{i}] needs at least a 'code' key")
            extra_keys = set(entry) - {"code", "reason", "path", "match", "required"}
            if extra_keys:
                raise ConfigError(
                    f"expect[{i}] has unknown key(s): {', '.join(sorted(extra_keys))}. "
                    "Expected: code, reason, path, match, required")
            if not isinstance(entry.get("required", True), bool):
                raise ConfigError(f"expect[{i}].required must be true or false")
            reason = str(entry.get("reason", "")).strip()
            if not reason:
                raise ConfigError(
                    f"expect[{i}] ({entry['code']}) has no 'reason'. An expected "
                    "change without a written reason cannot be reviewed later, "
                    "so it is not accepted."
                )
            match = entry.get("match", {})
            if not isinstance(match, dict):
                raise ConfigError(f"expect[{i}].match must be a table of single values")
            for key, value in match.items():
                field_name = f"expect[{i}].match.{key}"
                # TOML discards the original spelling (e.g. Z vs +00:00).
                # The same instant can be different text in a revision.
                if isinstance(value, (date, time)):
                    raise ConfigError(
                        f"{field_name}: quote dates and times to match their exact text")
                if isinstance(value, float) and not math.isfinite(value):
                    raise ConfigError(f"{field_name} must be a finite number")
                # MCP can also supply the JSON scalar null.
                if value is not None and not isinstance(value, (str, int, float, bool)):
                    raise ConfigError(f"{field_name}: match accepts only single values")
            expectations.append(Expectation(str(entry["code"]), match, reason=reason,
                                            path=str(entry.get("path", "**")),
                                            required=entry.get("required", True)))

        archive_data = data.get("archive", {})
        if not isinstance(archive_data, dict):
            raise ConfigError("archive must be a TOML table")
        archive_unknown = set(archive_data) - set(ARCHIVE_CONFIG_KEYS)
        if archive_unknown:
            raise ConfigError(
                "unknown archive key(s): "
                f"{', '.join(sorted(archive_unknown))}. Expected: "
                + ", ".join(ARCHIVE_CONFIG_KEYS)
            )
        archive_values = {
            ARCHIVE_CONFIG_KEYS[key]: value
            for key, value in archive_data.items()
        }
        try:
            archive = ArchiveLimits(**archive_values)
        except ValueError as e:
            raise ConfigError(f"archive: {e}") from None

        return cls(
            fail_on=fail_on,
            severity=sev,
            ignores=ignores,
            archive=archive,
            expectations=expectations,
            source=source,
        )

    # ------------------------------------------------------------------ apply
    def apply(self, file: str, findings: Iterable[Finding]
              ) -> tuple[list[Finding], list[tuple[Finding, str]]]:
        """Returns (kept, [(suppressed, why)]) with severities already adjusted."""
        kept: list[Finding] = []
        dropped: list[tuple[Finding, str]] = []
        for f in findings:
            override = self.severity.get(f.code)
            if override == OFF:
                dropped.append((f, f"severity.{f.code} = off"))
                continue
            hit = next((i for i in self.ignores if i.covers(f.code, file)), None)
            if hit is not None:
                dropped.append((f, f"ignore {hit.code} in {hit.path}: {hit.reason}"))
                continue
            if override:
                severity = Severity.parse(override)
                original = f.original_severity or f.severity
                f = replace(f, severity=severity,
                            original_severity=original if severity != original else None)
            kept.append(f)
        return kept, dropped


# ---------------------------------------------------------------- baseline
BASELINE_REASON = "in baseline"
_BODY_LOSSES = ("FID004", "FID005", "FID006", "FID007")
_REVISION_LOSSES = ("FID009", "FID010")
_LEVEL_SENSITIVE = ("PKG004", "REL002", "PPT001", "PPT003", "PPT004", "PPT006")


def _loss_scope(f: Finding) -> str | None:
    """Distinguish the last occurrence without keying on exact counts."""
    if f.code in ("FID001", "FID008", "FID016"):
        after = f.extra.get("after")
        if type(after) is int and after >= 0:
            return "total" if after == 0 else "partial"
    elif f.code in _BODY_LOSSES or f.code in _REVISION_LOSSES:
        # Bodies are grouped by text (and by story role for headers and
        # footers). Even an explicitly empty story can occupy several slots.
        lost, count = f.extra.get("lost"), f.extra.get("in_source")
        if type(lost) is int and type(count) is int and 0 < lost <= count:
            return "total" if lost == count else "partial"
    else:
        return None
    return "unknown"


def _fingerprint_field(value: str) -> str:
    """Escape the :: separator and boundary colons, keeping ordinary XPaths readable."""
    value = value.replace("%", "%25")
    if "::" in value or value.startswith(":") or value.endswith(":"):
        return value.replace(":", "%3A")
    return value


def _covered_paragraph_loss(f: Finding) -> bool:
    return f.code == "FID014" and f.extra.get("item") == {"covered_by": "FID003"}


def fingerprint(file: str, f: Finding) -> str:
    """Identity of a finding across runs.

    Deliberately excludes the message. Messages carry measurements - "text needs
    118pt in a 48pt box" - and a baseline keyed on those would go stale the
    moment anything moved by a point, which is the opposite of what a baseline
    is for. Path, code and location are the general identity. Checks that
    report several items at one location supply a stable item identifier.
    Fidelity findings use construct and story roles, or a digest of the
    lost body. The digest distinguishes bodies without writing
    document content into a baseline that is normally committed to source
    control.
    """
    stable = ""
    if f.code in ("FID001", "FID002"):
        tag = f.extra.get("tag")
        if tag:
            stable = f"tag={tag}"
    elif f.code in _BODY_LOSSES:
        body = f.extra.get("body")
        if isinstance(body, str):
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if f.code == "FID007":
                kind = f.extra.get("story_kind", "")
                variant = f.extra.get("variant", "")
                stable = f"story={kind}/{variant}:body-sha256={digest}"
            elif body:
                stable = f"body-sha256={digest}"
    elif f.code == "FID003":
        # An accepted loss accepts no larger one: the key names the tenths of
        # the text that went. Below one tenth it is the key 0.15.0 wrote.
        before, after = f.extra.get("before", 0), f.extra.get("after", 0) + f.extra.get("tracked_deleted", 0)
        tenths = 10 * (before - after) // before if before else 0
        if tenths > 0:
            stable = f"lost-tenths={tenths}"
    elif f.code == "FID008":
        tag = f.extra.get("tag", "")
        kind = f.extra.get("story_kind", "")
        variant = f.extra.get("variant", "")
        if tag:
            stable = f"story={kind}/{variant}:tag={tag}"
    elif f.code in _REVISION_LOSSES:
        body = f.extra.get("body")
        if isinstance(body, str):
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            stable = (f"tag={f.extra.get('tag', '')}:body-sha256={digest}"
                      f":lost={f.extra.get('lost', '')}")
    elif f.code == 'FID011':
        identity = [f.extra.get(key, '') for key in (
            'author', 'date', 'source_text_sha256', 'additional_text',
        )]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(',', ':')).encode('utf-8')).hexdigest()
        stable = f'insertion-growth-sha256={digest}'
    elif f.code == "FID012":
        # Story, kind and author; the count stays out so one more revision by
        # the same author is the same finding, and no name enters the baseline.
        identity = [f.extra.get(key, "") for key in ("story", "tag", "author")]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"revision-addition-sha256={digest}"
    elif f.code == "FID013":
        # Story, author and both texts, hashed: the same replacement is the
        # same finding, and no document text enters the baseline.
        identity = [f.extra.get(key, "") for key in ("story", "author", "deleted", "inserted")]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"wide-replacement-sha256={digest}"
    elif f.code == "FID014":
        # Hash both views of the paragraph so no text enters the baseline.
        identity = [f.extra.get(key, "") for key in (
            "story", "change", "before", "after", "before_original", "after_original")]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"paragraph-change-sha256={digest}"
    elif f.code == "FID015":
        # Which bookmarks, and whether anything still points at them, hashed:
        # losing another bookmark is another finding.
        identity = [f.extra.get("referenced", ""), f.extra.get("names", [])]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"bookmarks-sha256={digest}"
    elif f.code == "FID016":
        # Story, kind, how many and which bookmarks they pointed at, hashed:
        # losing another field of the same kind is another finding.
        identity = [f.extra.get(key, "") for key in ("story", "kind", "lost", "targets")]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"fields-sha256={digest}"
    elif f.code == "FID017":
        # The same two locations can acquire a different pair of review comments.
        moves = f.extra.get("moves", [])
        digest = hashlib.sha256(json.dumps(moves, ensure_ascii=True, sort_keys=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
        stable = f"swapped-comment-anchors-sha256={digest}"
    elif "item" in f.extra:
        encoded = json.dumps(f.extra["item"], ensure_ascii=True, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")
        stable = f"item-sha256={hashlib.sha256(encoded).hexdigest()}"

    fields = [str(file).replace(os.sep, "/"), f.code, f.part or f.where]
    if f.part and f.where:
        # Label the XPath to distinguish it from a discriminator after a single location.
        fields.append(f"where={f.where}")
    if stable:
        fields.append(stable)
    scope = _loss_scope(f)
    if scope is not None:
        # A partial and a total loss may both be errors (or both warnings
        # in a fallback). Keep the scope independent of the rule severity.
        fields.append(f"loss={scope}")
    if f.code == "FID014" and f.extra.get("lost") is True:
        fields.append("lost=true")
    elif (f.code == "FID014" and f.extra.get("story") == "document"
          and f.extra.get("change") == "removed" and not _covered_paragraph_loss(f)):
        # Keep the original v4 key for losses covered by FID003. A move
        # has the same source-side removal, so mark it separately.
        fields.append("lost=false")
    # A named XPath already distinguishes rStyle from pStyle and tblStyle.
    # A default namespace can leave only a wildcard in the last step.
    unnamed_style = f.code == "STY001" and (
        not f.where or f.where.rpartition("/")[2].startswith("*")
    )
    # Compare the checker's levels even when policy maps both to one level.
    # Ordinary paragraph edits keep their original v4 keys.
    level = f.original_severity or f.severity
    if (scope is not None or f.code in _LEVEL_SENSITIVE or unnamed_style
            or (f.code == "FID014" and level != Severity.INFO)):
        fields.append(f"level={level.value}")
    if f.code in _BODY_LOSSES and f.extra.get("change") == "missing":
        # 0.15.0 recorded a rewording with the key of a loss, and a backup copy
        # is a warning in both cases. Marking the loss keeps such an entry
        # from hiding it.
        fields.append("change=missing")
    return "::".join(_fingerprint_field(value) for value in fields)


#: An incomplete check or unmet request is not an accepted edit or a known
#: document defect. Use the same exclusions when writing and reading a baseline,
#: including a baseline that already contains one of these keys.
BASELINE_EXCLUSION_REASONS = {
    **dict.fromkeys(UNCHECKED, "part or all of the file could not be checked"),
    "INT001": "a check that did not complete cannot be baselined",
    "FID000": "the requested source comparison did not complete",
    "EXP001": "the edit did not satisfy a required expectation",
}
NOT_BASELINED = frozenset(BASELINE_EXCLUSION_REASONS) - {"XML001"}


def requires_explicit_policy(finding: Finding) -> bool:
    """Neither a baseline nor an expected edit may hide an incomplete check."""
    # Malformed XML in an unreachable part only raises a warning. If that
    # part later becomes reachable, the old allowance must not hide the error.
    original = finding.original_severity or finding.severity
    return finding.code in NOT_BASELINED or (
        finding.code == "XML001" and original == Severity.ERROR
    )


def make_baseline(results: dict[str, list[Finding]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for file, findings in results.items():
        for f in findings:
            if requires_explicit_policy(f):
                continue
            key = fingerprint(file, f)
            counts[key] = counts.get(key, 0) + 1
    return {
        "version": BASELINE_VERSION,
        "note": ("Findings recorded as already present. The check fails only on "
                 "new ones. Regenerate with --write-baseline after fixing some."),
        "findings": dict(sorted(counts.items())),
    }


def read_baseline(path: str | os.PathLike) -> dict[str, int]:
    p = Path(path)
    try:
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise ConfigError(
            f"baseline not found: {p}. Create one with --write-baseline {p}") from None
    except (ValueError, RecursionError) as e:
        raise ConfigError(f"{p} is not a ooxml-integrity baseline: cannot read JSON ({e})") from None
    except OSError as e:
        raise ConfigError(f"cannot read baseline {p}: {e.strerror or e}") from None
    if not isinstance(data, dict) or "findings" not in data:
        raise ConfigError(f"{p} is not a ooxml-integrity baseline")
    version = data.get("version")
    if type(version) is int and version == 1:
        raise ConfigError(
            f"{p} uses baseline version 1, whose fidelity fingerprints can hide "
            "a different new loss. Regenerate it with the same check command "
            f"and --write-baseline {p}"
        )
    if type(version) is int and version == 2:
        raise ConfigError(
            f"{p} uses baseline version 2, whose fingerprints can hide a new "
            "finding for a different item in the same part. Regenerate it with "
            f"the same check command and --write-baseline {p}"
        )
    if type(version) is int and version == 3:
        raise ConfigError(
            f"{p} uses baseline version 3, which can hide a total loss after "
            "a partial loss. Review the findings without --baseline, then "
            "regenerate with the same check command and --write-baseline FILE"
        )
    if type(version) is not int or version != BASELINE_VERSION:
        raise ConfigError(
            f"{p} uses unsupported baseline version {version!r}; this release "
            f"supports version {BASELINE_VERSION}. Regenerate it with the same "
            f"check command and --write-baseline {p}"
        )
    counts = data["findings"]
    # --write-baseline writes whole counts; bool is an int in Python, not a count.
    if not isinstance(counts, dict) or not all(
            type(v) is int and v >= 0 for v in counts.values()):
        raise ConfigError(f"{p} is not a ooxml-integrity baseline: its findings "
                          "must map each fingerprint to a count")
    return {str(k): v for k, v in counts.items()}


def apply_baseline(file: str, findings: list[Finding], allowance: dict[str, int], *,
                   overrides: Container[str] = (),
                   ) -> tuple[list[Finding], list[tuple[Finding, str]]]:
    """Drop findings the baseline already accounts for, one per recorded count.

    Counting rather than set membership: if a shape had one overflow recorded
    and now has two, the second is new and must be reported. A set would hide
    it. Explicit severity overrides still apply to a newly exposed loss.
    """
    kept: list[Finding] = []
    dropped: list[tuple[Finding, str]] = []
    for f in findings:
        key = fingerprint(file, f)
        if f.code == "FID014" and not allowance.get(key):
            # Older v4 writers did not distinguish a move from a removal
            # covered by FID003. An existing approval still covers the move.
            key = key.removesuffix("::lost=false")
        if not requires_explicit_policy(f) and allowance.get(key, 0) > 0:
            allowance[key] -= 1
            dropped.append((f, BASELINE_REASON))
        else:
            kept.append(f)
    # Match the original v4 removals first. Only the main text's FID003
    # covers paragraph losses, and only a baseline accepts individual ones.
    if any(f.code == "FID003" and f.extra.get("branch") != "fallback" for f, _ in dropped):
        for i, f in enumerate(kept):
            if not _covered_paragraph_loss(f):
                continue
            overridden = f.code in overrides or f.original_severity is not None
            level = f.severity if overridden else Severity.WARN
            kept[i] = replace(
                f, severity=level, original_severity=Severity.WARN if level != Severity.WARN else None,
                message=f"{f.message} (additional loss beyond the baseline)",
                extra={**f.extra, "lost": True},
            )
    return kept, dropped
