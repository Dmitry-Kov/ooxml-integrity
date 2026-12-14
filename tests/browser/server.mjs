// Serve the selected demo plus the same verified examples as Pages, on loopback.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';
import { site } from './site.mjs';
import { reviewFiles, transferFiles } from '../../research/prepare_review_site.mjs';

const examples = reviewFiles();
const reviewPrefix = '/review/files/';
const transfers = transferFiles();
const transferPrefix = '/transfer/data/';
const types = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css',
  '.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  '.json':'application/json', '.py':'text/plain', '.ttf':'font/ttf', '.whl':'application/zip'};
createServer(async (request, response) => {
  try {
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    if (pathname === '/favicon.ico') { response.writeHead(204); response.end(); return; }
    const path = resolve(site, '.' + (pathname.endsWith('/') ? pathname + 'index.html' : pathname));
    if (!path.startsWith(site + sep)) { response.writeHead(403); response.end(); return; }
    const bytes = pathname.startsWith(reviewPrefix)
      ? examples.get(pathname.slice(reviewPrefix.length))
      : pathname.startsWith(transferPrefix)
        ? transfers.get(pathname.slice(transferPrefix.length))
        : await readFile(path);
    if (!bytes) { response.writeHead(404); response.end('Not found'); return; }
    response.writeHead(200, {'Content-Type': types[extname(path)] || 'application/octet-stream', 'Cache-Control':'no-store'});
    response.end(bytes);
  } catch {
    response.writeHead(404); response.end('Not found');
  }
}).listen(8766, '127.0.0.1');
