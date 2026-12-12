// Stage the public demo and only the recorded synthetic review examples.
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

if (process.argv[1] && resolve(process.argv[1]) === script) {
  if (process.argv.length !== 3) throw new Error('Usage: node research/prepare_review_site.mjs NEW_DIRECTORY');
  const demo = resolve(root, 'demo');
  const target = resolve(process.argv[2]);
  const output = resolve(realpathSync(dirname(target)), basename(target));
  if (output.startsWith(demo + sep)) throw new Error('Stage the site outside demo/');
  for (const reserved of ['_preview.json', '_wheels', 'review/files']) {
    if (existsSync(resolve(demo, reserved))) throw new Error(`Unexpected generated path: demo/${reserved}`);
  }
  const files = reviewFiles();
  mkdirSync(output); // Never merge with or replace another directory.
  cpSync(demo, output, {
    recursive: true,
    filter(path) {
      if (lstatSync(path).isSymbolicLink()) throw new Error(`Unexpected link in demo: ${path}`);
      return basename(path) !== '__pycache__' && !path.endsWith('.pyc');
    },
  });
  for (const [name, bytes] of files) {
    const path = resolve(output, 'review/files', name);
    mkdirSync(dirname(path), {recursive: true});
    writeFileSync(path, bytes, {flag: 'wx'});
  }
}
