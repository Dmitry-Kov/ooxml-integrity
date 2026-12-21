# Replay the ibisOffice comment checks

Start at the root of an ooxml-integrity checkout. The files in this
experiment are synthetic. Find the [DOCX outputs](../../examples/docx-ibis-0813/)
under `examples/` and the two engine logs under `evidence/`. The inputs and
review identities are fictional. The archived [Word record](word.json) and the
[checker results](results.json) are separate observations.

## Check the saved files

Use Python 3.12.16 and a fresh environment. The two verification commands
work offline after installation.

```sh
kit="$PWD/evidence/docx-ibis-0813"
examples="$PWD/examples"
work=$(mktemp -d)
echo "$work"
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install ooxml-integrity==0.15.0 lxml==6.2.1
shasum -a 256 -c "$kit/SHA256SUMS"
"$py" "$kit/evaluate.py"
```

Expect 3/12 files with the intended markers in the prior set and 12/12
in v0.8.13, plus four extra Markdown imports and 17 stored Word checks.
A successful replay reproduces the earlier losses too.

The [evaluator](evaluate.py) uses the package reader and XML parser, then
compares simple body paragraphs, ordered anchors, comment definitions
and tracked insertion text and author against explicit expectations.
It checks the body of the Markdown export, including the exact positions
of comment tokens, ignoring the YAML preamble. It runs
`verify(target, against=source, coverage=False)` separately. The Word
observations are checked only against the original hashes.

## Rebuild the engine outputs

Continue in the same shell. This requires Git, Rust and Cargo 1.100.1,
macOS command line tools, network access and several GB of temporary space.
The captured platform was Apple Silicon, macOS 27.2.1 (26B131). Use
separate build directories. Both checkouts declare Cargo package version
0.8.0, so the commit and lockfile identify the engine.

```sh
mkdir "$work/run"
export RUST_MIN_STACK=16777216 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
ulimit -s 32768
for build in 3eb7355f v0.8.13; do
    case "$build" in
        3eb7355f) rev=3eb7355f775abf32116d1f6ed84c59fd44a3fda6 ;;
        v0.8.13) rev=8a651269b02cf44772925dcaaadf5a8f4f20ff0e ;;
    esac
    src="$work/$build"
    git init -q "$src"
    git -C "$src" fetch --depth=1 --no-tags https://github.com/ibisjp/ibis-office.git "$rev"
    git -C "$src" switch --detach FETCH_HEAD
    git -C "$src" submodule update --init --depth 1 --jobs 4 -- forks
    shasum -a 256 "$src/Cargo.lock" "$src/crates/ibis-formats/src/save/docx.rs"
    cp "$kit/ibis_419.rs" "$src/crates/ibis-formats/examples/"
    export CARGO_TARGET_DIR="$work/target-$build"
    cargo tree --manifest-path "$src/Cargo.toml" --locked -p ibis-formats --target aarch64-apple-darwin > "$work/$build.tree"
    cargo build --manifest-path "$src/Cargo.toml" --frozen -j 4 -p ibis-formats --example ibis_419
    probe="$CARGO_TARGET_DIR/debug/examples/ibis_419"
    if [ "$build" = v0.8.13 ]; then
        "$probe" "$examples" "$work/run/$build" --reimport
    else
        "$probe" "$examples" "$work/run/$build"
    fi
done
"$py" "$kit/evaluate.py" --replay "$work/run"
```

| Input | SHA-256 |
| --- | --- |
| 3eb7355f Cargo.lock | `54eda9ab80c35fce3663496c7a918a5e4fcecbb7de296368b26b39a103043b93` |
| 3eb7355f writer | `85f3e21aa5e7c63944a4f57fb913192681c619ac8a8bc63503accb6f37cad421` |
| v0.8.13 Cargo.lock | `50fae3cce99aa0d6c936e3d173c23fd97ead8908e02d2dcfe9d90b7484397431` |
| v0.8.13 writer | `321e542026b66682aa4309683cf519b1df712aaf0f96f34f0c05480fc1de4879` |

The [Rust example](ibis_419.rs) starts from fresh inputs, using
`FlowCommand::InsertText` for paragraph breaks. It counts marker
placeholders for edit positions and omits them for visible offsets. It
saves the DOCX to disk and reads those bytes back with both `open` and
`read`. The two reloaded snapshots must agree. A second save of the
reopened document must also round-trip to that state. The log records
whether the two saves were byte-identical. Only `--reimport` additionally
converts selected exported Markdown strings into new DOCX files.

The v0.8.13 optimized build gave identical DOCX files and engine log
here. The [eight upstream comment tests](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/tests/issue419_copy_comments.rs)
also passed in the default test profile.

```sh
src="$work/v0.8.13"
export CARGO_TARGET_DIR="$work/target-v0.8.13"
cargo build --manifest-path "$src/Cargo.toml" --frozen --release -j 3 -p ibis-formats --example ibis_419
"$CARGO_TARGET_DIR/release/examples/ibis_419" "$examples" "$work/optimized" --reimport
diff -r "$work/run/v0.8.13" "$work/optimized"
cargo test --manifest-path "$src/Cargo.toml" --frozen -j 2 -p ibis-formats --test issue419_copy_comments -- --test-threads=1
```

## Separate test limitation

The broader upstream [rich Markdown test](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/markdown.rs#L6344-L6483)
failed in the v0.8.13 default test profile before its reloaded-comment
assertion. It passed at 3eb7355f and in the v0.8.13 optimized profile.
We reproduced the debug assertion with a single footnote and no comments.
The [reader](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/docx.rs#L2567-L2570)
counts a separator, the [writer](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/save/docx.rs#L567-L569)
skips it and the [debug assertion](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/docx.rs#L1583-L1586)
compares 1 with 0. This is outside the comment corpus. To repeat, run
the following commands individually. Expect the first to exit 101 with
that assertion and the second to pass.

```sh
cargo test --manifest-path "$src/Cargo.toml" --frozen -j 2 -p ibis-formats --lib -- rich_markdown_roundtrips_and_saves_to_valid_docx --nocapture
cargo test --manifest-path "$src/Cargo.toml" --frozen --release -j 3 -p ibis-formats --lib -- rich_markdown_roundtrips_and_saves_to_valid_docx --nocapture
```

## Repeat the Word check

For each file in [word.json](word.json), verify its SHA-256 and work
from a fresh copy. Open with all markup visible in Word for Mac.
Record any recovery prompt separately. Under **Review → Reviewing**,
record the comment count. Check the authors and messages in the UI.
Where `visible_words` is present, inspect the highlighted words on the
page, including paragraph breaks. For the point, check the preceding
words. Close without saving and verify the file hash again.
