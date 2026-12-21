// Copy this example into each pinned checkout's crates/ibis-formats/examples/.
// No edits to the engine, no UI and no local Office files.
use ibis_doc_model::{Block, Command, Document, FlowCommand, FlowPos, FlowRunKind, Presentation};
use ibis_formats::{
    SaveOptions,
    markdown::{export_markdown, open_markdown},
};
use serde_json::{Value, json};
use std::{env, fs, path::Path};

fn capture(doc: &Presentation) -> Value {
    let flow = doc.flow.as_deref().unwrap();
    let mut text = Vec::new();
    let mut marks = Vec::new();
    for block in &flow.body {
        let Block::Paragraph(p) = block else {
            panic!("expected a plain body")
        };
        let mut line = String::new();
        for r in &p.runs {
            let (kind, id) = match &r.kind {
                FlowRunKind::CommentStart(id) => ("start", id),
                FlowRunKind::CommentEnd(id) => ("end", id),
                FlowRunKind::CommentRef(id) => ("ref", id),
                FlowRunKind::Text(s) => {
                    line.push_str(s);
                    continue;
                }
                _ => panic!("unexpected run in synthetic paragraph"),
            };
            // Align with XML: paragraph number, visible character offset, marker, ID.
            marks.push(json!([text.len() + 1, line.chars().count(), kind, id]));
        }
        text.push(line);
    }
    let comments: Vec<_> = flow
        .comments
        .iter()
        .map(|c| {
            let [Block::Paragraph(p)] = c.blocks.as_slice() else {
                panic!("expected a simple comment")
            };
            json!([c.id, c.author, p.text()])
        })
        .collect();
    json!({"paragraphs": text, "markers": marks, "comments": comments,
           "markdown": export_markdown(flow, &doc.media)})
}

fn split(doc: &mut Document, needle: &str) {
    let flow = doc.presentation().flow.as_deref().unwrap();
    let matches: Vec<_> = flow
        .body
        .iter()
        .filter_map(|block| {
            let Block::Paragraph(p) = block else {
                return None;
            };
            let text = p.text();
            // The editor, unlike XML, counts marker placeholders in FlowPos.
            text.find(needle)
                .map(|offset| FlowPos::new(p.id, text[..offset].chars().count()))
        })
        .collect();
    let [at] = matches.as_slice() else {
        panic!("expected one match for {needle:?}")
    };
    doc.execute(vec![Command::Flow(FlowCommand::InsertText {
        at: *at,
        text: "\n".into(),
        format: None,
    })])
    .unwrap();
}

fn main() {
    let args: Vec<_> = env::args_os().collect();
    assert!(
        args.len() == 3 || (args.len() == 4 && args[3] == "--reimport"),
        "ibis_419 EXAMPLES NEW_OUTPUT_DIRECTORY [--reimport]"
    );
    let inputs = Path::new(&args[1]);
    let out = Path::new(&args[2]);
    fs::create_dir(out).unwrap();
    let mut results = json!({});
    let extra = args.len() == 4;
    if extra {
        fs::create_dir(out.join("reimport")).unwrap();
    }
    let annotated = "Please send the schedule. {>>Reviewer A: Check the room list.<<}\n";
    let cases: &[(&str, &[&str])] = &[
        ("unchanged", &[]),
        ("before", &["Please send the \u{fffc}final"]),
        ("inside", &["schedule"]),
        ("after", &["by Friday."]),
        ("first", &[]),
        ("second", &[]),
        ("boundary", &["\u{fffc}final"]),
        ("twice", &["schedule", "edule"]),
        ("point", &["Room 12"]),
        ("reference", &["Room 12"]),
        ("span", &["capacity"]),
        ("two", &[]),
    ];
    let two =
        "Plan\n\nRoom 12{>>Reviewer A: Check the room.<<} Café ☕{>>Reviewer B: Bring mugs.<<}\n";
    for &(name, cuts) in cases {
        let opened = match name {
            "first" => open_markdown(annotated.as_bytes().to_vec()),
            "second" => {
                open_markdown(format!("Workshop delivery plan\n\n{annotated}").into_bytes())
            }
            "two" => open_markdown(two.as_bytes().to_vec()),
            "point" | "reference" | "span" => ibis_formats::open(
                fs::read(inputs.join(format!("docx-comment-transfer/{name}/source.docx"))).unwrap(),
            ),
            _ => ibis_formats::open(fs::read(inputs.join("docx-review/source.docx")).unwrap()),
        }
        .unwrap();
        let mut doc = Document::new(opened.presentation);
        for cut in cuts {
            split(&mut doc, cut);
        }
        let edited = capture(doc.presentation());
        let path = out.join(format!("{name}.docx"));
        let bytes = opened
            .source
            .save(doc.presentation(), SaveOptions::default())
            .unwrap();
        fs::write(&path, bytes).unwrap();
        let saved = fs::read(&path).unwrap();
        let reopened = ibis_formats::open(saved.clone()).unwrap();
        let reloaded = capture(&reopened.presentation);
        assert_eq!(capture(&ibis_formats::read(&saved).unwrap()), reloaded);
        let again = reopened
            .source
            .save(&reopened.presentation, SaveOptions::default())
            .unwrap();
        assert_eq!(capture(&ibis_formats::read(&again).unwrap()), reloaded);
        // An extra Markdown import is a different operation from the DOCX reopen.
        if extra && matches!(name, "inside" | "second" | "point" | "reference") {
            let md = reloaded["markdown"].as_str().unwrap();
            let imported = open_markdown(md.as_bytes().to_vec()).unwrap();
            let bytes = imported
                .source
                .save(&imported.presentation, SaveOptions::default())
                .unwrap();
            fs::write(out.join("reimport").join(format!("{name}.docx")), bytes).unwrap();
        }
        results[name] =
            json!({"edited": edited, "reloaded": reloaded, "identical_resave": saved == again});
        println!(
            "{name}: editor == reload: {}, byte-identical resave: {}",
            edited == reloaded,
            saved == again
        );
    }
    fs::write(
        out.join("model.json"),
        serde_json::to_string_pretty(&results).unwrap() + "\n",
    )
    .unwrap();
}
