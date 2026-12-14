import {test, expect} from '@playwright/test';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {root} from './site.mjs';

const dir = resolve(root, 'evidence/docx-comment-transfer');
const {results} = JSON.parse(readFileSync(resolve(dir, 'results.json'), 'utf8'));
const button = (page, run, input) =>
  page.locator('button[data-run="' + run + '"][data-case="' + input + '"]');

test('Comment benchmark uses the captured outcomes and both CLI runs for every operation', async ({page}) => {
  const requests = [], errors = [];
  page.on('request', request => requests.push(new URL(request.url())));
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/transfer/');
  await expect(page.locator('#experiment')).toBeVisible();
  await expect(page.locator('td button')).toHaveCount(40);
  await expect(page.locator('#legend b')).toHaveText(['30', '5', '1', '4']);
  await expect(page.locator('#totals')).toContainText('8 of 40');
  await expect(page.locator('#totals')).toContainText('10 with the source');
  for (const [file, sample] of Object.entries(results)) {
    const [input, run] = file.replace(/\.docx$/, '').split('/');
    const cell = button(page, run, input);
    await cell.click();
    await expect(cell).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('#status')).toHaveClass(sample.word);
    await expect(page.locator('#check-exit')).toHaveText('Exit ' + sample.check.exit);
    await expect(page.locator('#against-exit')).toHaveText('Exit ' + sample.against.exit);
    await expect(page.locator('#output')).toHaveAttribute('href', 'data/files/' + file);
    await expect(page.locator('#source')).toHaveAttribute('href', 'data/files/' + input + '/source.docx');
  }
  await button(page, 'compose-append', 'point').click();
  await expect(page.locator('#after')).toBeHidden();
  await expect(page.locator('#why')).toContainText('FID000');
  await button(page, 'pandoc-markdown', 'reference').click();
  await expect(page.locator('#before .pin')).toBeVisible();
  await expect(page.locator('#after .pin')).toHaveCount(0);
  await expect(page.locator('#observation')).toContainText('Only the note on');
  await page.locator('summary').click();
  await expect(page.locator('#commands-body')).toContainText('error:FID004');
  await expect(page.locator('#commands-body')).toContainText('reference-pandoc-markdown.docx --no-config --against reference-source.docx');
  for (const id of ['source', 'output']) {
    const downloading = page.waitForEvent('download');
    await page.locator('#' + id).click();
    const download = await downloading;
    const expected = id === 'source' ? 'source.docx' : 'pandoc-markdown.docx';
    expect(download.suggestedFilename()).toBe('reference-' + expected);
    expect(readFileSync(await download.path()).equals(readFileSync(resolve(root, 'examples/docx-comment-transfer/reference', expected)))).toBe(true);
  }
  await button(page, 'pandoc-markdown', 'reference').press('ArrowLeft');
  await expect(button(page, 'pandoc-markdown', 'point')).toBeFocused();
  await expect(page.locator('#after .pin')).toBeVisible();
  await page.keyboard.press('ArrowUp');
  await expect(button(page, 'pandoc-direct', 'point')).toHaveAttribute('aria-pressed', 'true');
  await page.reload();
  await expect(button(page, 'pandoc-direct', 'point')).toHaveAttribute('aria-pressed', 'true');
  expect(errors).toEqual([]);
  expect(requests.every(url => url.origin === new URL(page.url()).origin)).toBe(true);
});

test('Comment benchmark retries a missing record and keeps the selected example on mobile', async ({page}) => {
  await page.setViewportSize({width:390, height:820});
  await page.route('**/transfer/data/word.json', route => route.fulfill({status:503, body:'Unavailable'}), {times:1});
  await page.goto('/transfer/?lang=ru&run=python-paragraph&case=span');
  await expect(page.locator('#failure')).toBeVisible();
  await expect(page.locator('#experiment')).toBeHidden();
  await page.locator('#retry').click();
  await expect(page.locator('#failure')).toBeHidden();
  await expect(page.locator('html')).toHaveAttribute('lang', 'ru');
  const selected = button(page, 'python-paragraph', 'span');
  await expect(selected).toHaveAttribute('aria-pressed', 'true');
  await selected.click();
  await expect(page.locator('#detail')).toBeFocused();
  await expect(page.locator('#before mark')).toContainText('Check capacity');
  await expect(page.locator('#after .pin')).toBeVisible();
  await expect(page.locator('#status')).toHaveText('Нет выделения');
  await expect(page.locator('#check-codes')).toHaveText('CMT002');
  await page.locator('#back').click();
  await expect(selected).toBeFocused();
  await page.locator('#en').click();
  await expect(selected).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('#status')).toHaveText('Selection lost');
  await page.setViewportSize({width:320, height:680});
  await page.locator('summary').click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});
