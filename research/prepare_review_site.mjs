// Stage the public demo with checksum-verified synthetic examples and measurements.
import { createHash } from 'node:crypto';
import { cpSync, existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import { basename, dirname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(import.meta.url);
const root = resolve(dirname(script), '..');

export function reviewFiles() {
  const sums = readFileSync(resolve(root, 'evidence/docx-review-examples/SHA256SUMS'), 'utf8');
  const files = new Map();
  for (const line of sums.trimEnd().split(/\r?\n/)) {
    const [digest, name] = line.split('  ');
    if (!/^(source|(wordcraft|ibisoffice|jubarte)\/[a-z-]+)\.docx$/.test(name) ||
        line !== `${digest}  ${name}` || files.has(name)) {
      throw new Error(`Unexpected review example entry: ${line}`);
    }
    const path = resolve(root, 'examples/docx-review', name);
    if (realpathSync(path) !== path) throw new Error(`Unexpected link in review examples: ${name}`);
    const bytes = readFileSync(path);
    if (createHash('sha256').update(bytes).digest('hex') !== digest) {
      throw new Error(`Review example checksum mismatch: ${name}`);
    }
    files.set(name, bytes);
  }
  if (files.size !== 10) throw new Error('Expected exactly ten review examples');
  return files;
}

// Only the Word samples and the two JSON records belong on the results page.
// The scripts, cover and Markdown intermediates remain available in Git.
export function transferFiles() {
  const dir = resolve(root, 'evidence/docx-comment-transfer');
  const sums = readFileSync(resolve(dir, 'SHA256SUMS'), 'utf8');
  const files = new Map();
  const sample = /^examples\/docx-comment-transfer\/(range|point|reference|span)\/(source|python-(save|run|paragraph)|editor-(save|replace|rewrite)|compose-(master|append)|pandoc-(direct|markdown))\.docx$/;
  const record = /^evidence\/docx-comment-transfer\/(results|word)\.json$/;
  for (const line of sums.trimEnd().split(/\r?\n/)) {
    const [digest, source] = line.split('  ');
    if (/^examples\/docx-comment-transfer\/(cover\.docx|(range|point|reference|span)\/intermediate\.md)$/.test(source)) continue;
    const file = sample.exec(source);
    const name = file ? 'files/' + file[1] + '/' + file[2] + '.docx'
      : record.test(source) ? basename(source) : null;
    if (!name || line !== digest + '  ' + source || files.has(name)) {
      throw new Error('Unexpected comment benchmark entry: ' + line);
    }
    const path = resolve(root, source);
    if (realpathSync(path) !== path) throw new Error(`Unexpected link in comment benchmark: ${name}`);
    const bytes = readFileSync(path);
    if (createHash('sha256').update(bytes).digest('hex') !== digest) {
      throw new Error(`Comment benchmark checksum mismatch: ${name}`);
    }
    files.set(name, bytes);
  }
  if (files.size !== 46) throw new Error('Expected 44 DOCX samples and two measurement records');
  return files;
}

if (process.argv[1] && resolve(process.argv[1]) === script) {
  if (process.argv.length !== 3) throw new Error('Usage: node research/prepare_review_site.mjs NEW_DIRECTORY');
  const demo = resolve(root, 'demo');
  const target = resolve(process.argv[2]);
  const output = resolve(realpathSync(dirname(target)), basename(target));
  if (output.startsWith(demo + sep)) throw new Error('Stage the site outside demo/');
  for (const reserved of ['_preview.json', '_wheels', 'review/files', 'transfer/data']) {
    if (existsSync(resolve(demo, reserved))) throw new Error(`Unexpected generated path: demo/${reserved}`);
  }
  const collections = [['review/files', reviewFiles()], ['transfer/data', transferFiles()]];
  mkdirSync(output); // Never merge with or replace another directory.
  cpSync(demo, output, {
    recursive: true,
    filter(path) {
      if (lstatSync(path).isSymbolicLink()) throw new Error(`Unexpected link in demo: ${path}`);
      return basename(path) !== '__pycache__' && !path.endsWith('.pyc');
    },
  });
  for (const [prefix, files] of collections) {
    for (const [name, bytes] of files) {
      const path = resolve(output, prefix, name);
      mkdirSync(dirname(path), {recursive: true});
      writeFileSync(path, bytes, {flag: 'wx'});
    }
  }
}
