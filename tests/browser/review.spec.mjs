import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { checkerVersion, root } from './site.mjs';

const variant = (page, id) => page.locator(`button[data-variant="${id}"]`).click();

async function checked(page, name, ...errors) {
  const exit = errors.length ? '1' : '0';
  await expect(page.locator(`#result[data-file="${name}"][data-exit="${exit}"]`))
    .toBeVisible({timeout:120_000});
  const report = JSON.parse(await page.locator('#json').textContent());
  expect(report.version).toBe(checkerVersion);
  const [file] = report.files;
  expect(file.path).toBe(name);
  expect(file).not.toHaveProperty('coverage');
  expect(file.summary).toMatchObject({error:errors.length, warn:0});
  expect(file.findings.filter(f => f.severity === 'error').map(f => f.code).sort()).toEqual(errors);
  return file;
}

test('DOCX review: compare real outputs, repair a copy and retry a failed file download', async ({page, context}, info) => {
  const requests = [], errors = [];
  context.on('request', request => requests.push({method:request.method(), url:new URL(request.url())}));
  page.on('pageerror', error => errors.push(String(error)));
  await page.goto('/review/');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await checked(page, 'before-reply.docx', 'CMT005');
  await info.attach('review-en', {body:await page.screenshot({fullPage:true}), contentType:'image/png'});
  await page.locator('#report > summary').click();
  await expect(page.locator('#human')).toBeVisible();
  await expect(page.locator('#human')).toContainText('CMT005');
  await page.locator('#report > summary').click();

  await page.locator('#repair').click();
  await checked(page, 'repaired.docx');
  await expect(page.locator('#download')).toHaveAttribute('href', /^blob:/);
  const downloading = page.waitForEvent('download');
  await page.locator('#download').click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe('repaired.docx');
  const bytes = readFileSync(await download.path());
  expect(bytes.readUInt32LE()).toBe(0x04034b50);
  expect(bytes.includes('word/document.xml')).toBe(true);
  expect(bytes.includes('word/comments.xml')).toBe(true);
  expect(bytes.equals(readFileSync(resolve(root, 'examples/docx-review/wordcraft/before-reply.docx')))).toBe(false);

  await variant(page, 'after');
  await checked(page, 'after-reply.docx');
  await expect(page.locator('#download')).toBeHidden();
  for (const [id, codes] of [['child', ['CMT005']], ['root', []]]) {
    await variant(page, id);
    const file = await checked(page, `old-${id}.docx`, ...codes);
    expect(file.suppressed).toMatchObject([{code:'CMT005', message:expect.stringContaining('id=1')}]);
    if (id === 'child') expect(file.findings.find(f => f.code === 'CMT005').message).toContain('id=2');
    await expect(page.locator('#human')).toContainText('[hidden] CMT005');
  }

  await page.locator('#ibisoffice').click();
  await checked(page, 'split.docx', 'CMT001', 'CMT003', 'CMT005', 'FID001');
  await context.route('**/ibisoffice/split-patched.docx', route =>
    route.fulfill({status:503, body:'Unavailable'}), {times:1});
  await variant(page, 'patched');
  await expect(page.locator('#retry')).toBeVisible();
  expect(await page.locator('#result').getAttribute('data-exit')).toBeNull();
  await page.locator('#retry').click();
  await checked(page, 'split-patched.docx');

  await page.locator('#jubarte').click();
  const rejected = await checked(page, 'thread-rejected.docx', 'FID001', 'FID004', 'FID004');
  expect(rejected.findings.find(f => f.code === 'FID001').extra)
    .toEqual({tag:'commentReference', before:3, after:1});
  await variant(page, 'kept');
  const kept = await checked(page, 'thread-kept.docx');
  for (const file of [rejected, kept]) {
    expect(file.expected).toMatchObject([{code:'FID001', extra:{tag:'ins', before:2, after:1}}]);
  }
  await variant(page, 'unchanged');
  expect((await checked(page, 'thread-redline.docx', 'EXP001')).expected).toEqual([]);
  expect(errors).toEqual([]);
  expect(requests.every(r => r.method === 'GET')).toBe(true);
  expect(requests.some(r => r.url.pathname.includes('/fonts/'))).toBe(false);
  const files = requests.filter(r => r.url.pathname.endsWith('.docx'));
  expect(new Set(files.map(r => r.url.pathname)).size).toBe(10);
  expect(files.every(r => r.url.href.startsWith(new URL('/review/files/', page.url()).href))).toBe(true);
});

test('Russian DOCX review: switch examples during Python startup on a narrow screen', async ({page, context}, info) => {
  const load = Promise.withResolvers();
  await context.route('**/pyodide.mjs', async route => {
    await load.promise;
    await route.continue();
  });
  await page.setViewportSize({width:360, height:800});
  await page.goto('/review/?lang=ru#jubarte', {waitUntil:'domcontentloaded'});
  try {
    await expect(page.locator('html')).toHaveAttribute('lang', 'ru');
    await expect(page.locator('h1')).toContainText(/[а-я]/i);
    await expect(page.locator('#jubarte')).toHaveAttribute('aria-selected', 'true');
    await page.locator('#wordcraft').click();
    await variant(page, 'child');
    await variant(page, 'root');
    expect(await page.locator('#result').getAttribute('data-exit')).toBeNull();
  } finally {
    load.resolve();
  }
  await checked(page, 'old-root.docx');
  await info.attach('review-ru', {body:await page.screenshot({fullPage:true}), contentType:'image/png'});
  await page.locator('#report > summary').click();
  await page.locator('#report details > summary').click();
  await expect(page.locator('#json')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  await page.locator('#en').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await page.locator('#ru').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'ru');
});
