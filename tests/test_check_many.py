"""A batch must retain every document's findings without putting its bytes in a key."""
from __future__ import annotations

import io
from pathlib import Path

import pytest

from ooxml_integrity import ERROR, ArchiveLimits, LoadedPackage, check_many


@pytest.fixture
def broken(runs_dir):
    return (runs_dir / "t4_fast_fee/agreement.docx").read_bytes()


def codes(findings):
    return [(f.code, f.severity) for f in findings]


@pytest.mark.parametrize("wrap, label", [
    (LoadedPackage.open, "<bytes>"),
    (bytes, "<bytes>"),
    (bytearray, "<bytes>"),
    (memoryview, "<bytes>"),
    (io.BytesIO, "<stream>"),
    (lambda raw: LoadedPackage.open(io.BytesIO(raw)), "<stream>"),
])
@pytest.mark.parametrize("broken_first", [True, False])
def test_colliding_inputs_keep_their_own_results(base_docx, broken, wrap, label, broken_first):
    clean = base_docx.read_bytes()
    inputs = (broken, clean) if broken_first else (clean, broken)
    batch = check_many(wrap(raw) for raw in inputs)

    error = [("CMT005", ERROR)]
    assert [codes(fs) for fs in batch.values()] == ([error, []] if broken_first else [[], error])
    assert list(batch) == [f"{label} #1", f"{label} #2"]


def test_paths_and_unique_labels_keep_their_spelling(base_docx, broken, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = Path("clean.docx")
    path.write_bytes(base_docx.read_bytes())
    loaded = LoadedPackage.open(broken, label="uploaded.docx")
    with base_docx.open("rb") as stream:
        batch = check_many(["./clean.docx", path, loaded, stream, broken])
    assert list(batch) == ["./clean.docx", str(path), "uploaded.docx", str(base_docx), "<bytes>"]
    assert [codes(fs) for fs in batch.values()] == [
        [], [], [("CMT005", ERROR)], [], [("CMT005", ERROR)]]
    assert check_many(iter(())) == {}


@pytest.mark.parametrize("reserved_first", [True, False])
def test_generated_keys_skip_literal_labels_in_either_order(base_docx, broken, reserved_first):
    a = LoadedPackage.open(broken, label="upload")
    b = LoadedPackage.open(base_docx, label="upload")
    named = LoadedPackage.open(base_docx, label="upload #1")
    batch = check_many([named, a, b] if reserved_first else [a, b, named])
    assert set(batch) == {"upload #1", "upload #2", "upload #3"}
    assert codes(batch["upload #2"]) == [("CMT005", ERROR)]
    assert batch["upload #1"] == batch["upload #3"] == []


@pytest.mark.parametrize("path_first", [True, False])
def test_a_path_keeps_its_key_even_when_a_snapshot_uses_it(
    tmp_path, base_docx, broken, path_first,
):
    path = tmp_path / "fee.docx"
    path.write_bytes(broken)
    snapshot = LoadedPackage.open(path)
    path.write_bytes(base_docx.read_bytes())
    numbered = tmp_path / "fee.docx #2"
    numbered.write_bytes(base_docx.read_bytes())

    inputs = [path, snapshot] if path_first else [snapshot, path]
    batch = check_many([*inputs, numbered])
    assert len(batch) == 3
    assert batch[str(path)] == batch[str(numbered)] == []
    assert codes(batch[f"{path} #3"]) == [("CMT005", ERROR)]


def test_repeated_path_is_checked_before_requesting_the_next_input(tmp_path, base_docx, broken):
    path = tmp_path / "version.docx"

    def versions():
        path.write_bytes(broken)
        yield str(path)
        path.write_bytes(base_docx.read_bytes())
        yield path

    batch = check_many(versions())
    assert list(batch) == [str(path), f"{path} #2"]
    assert codes(batch[str(path)]) == [("CMT005", ERROR)]
    assert batch[f"{path} #2"] == []


def test_stream_names_and_package_labels_share_the_same_keys(base_docx, broken):
    class Upload(io.BytesIO):
        name = Path("upload.docx")

    def inputs():
        with Upload(broken) as stream:
            yield stream
        yield LoadedPackage.open(base_docx, label="upload.docx")

    batch = check_many(inputs())
    assert list(batch) == ["upload.docx #1", "upload.docx #2"]
    assert codes(batch["upload.docx #1"]) == [("CMT005", ERROR)]
    assert batch["upload.docx #2"] == []


@pytest.mark.parametrize("name", [None, "", 3, b"private-name"])
def test_stream_fallback_never_formats_the_stream_or_binary_name(broken, name):
    class Upload(io.BytesIO):
        def __str__(self):
            raise AssertionError("formatting a stream may expose its content")

        __repr__ = __str__

    stream = Upload(broken)
    stream.name = name
    stream.seek(7)
    batch = check_many([stream])
    assert list(batch) == ["<stream>"]
    assert codes(batch["<stream>"]) == [("CMT005", ERROR)]
    assert stream.tell() == 7 and not stream.closed


def test_unreadable_and_oversized_inputs_remain_separate_without_disclosing_content(tmp_path):
    private = b"private-document-marker"
    missing = tmp_path / "missing.docx"
    batch = check_many(
        [private, bytearray(private), memoryview(private * 100), missing],
        limits=ArchiveLimits(max_archive_bytes=128),
    )
    assert list(batch) == ["<bytes> #1", "<bytes> #2", "<bytes> #3", str(missing)]
    assert [codes(fs) for fs in batch.values()] == [
        [("PKG002", ERROR)], [("PKG002", ERROR)], [("PKG007", ERROR)], [("PKG000", ERROR)]]
    assert private.decode() not in repr(batch)
