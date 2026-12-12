import { test, expect } from '@playwright/test';

test('compare a detached and an attached comment without uploading a file', async ({page}, info) => {
  const requests = [];
  page.on('request', req => requests.push(req.url()));
  await page.clock.install();
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/comment/index.html');
  const url = page.url();
  const amount = page.locator('#amount');
  const outcome = page.locator('#outcome');
  await expect(amount).toHaveText('EUR 12,000');
  await page.getByRole('button', {name: /Edit A/}).click();
  await expect(amount).toHaveText('EUR 14,000');
  await expect(page.locator('#detail')).toContainText('CMT005');
  await expect(page.locator('#detail')).toContainText('FID001');
  await expect(outcome).toHaveText('exit 1');
  await info.attach('detached-en', {body:await page.screenshot({fullPage:true}), contentType:'image/png'});
  await page.getByRole('button', {name: /Edit B/}).click();
  await expect(amount).toHaveText('EUR 14,000');
  await expect(outcome).toHaveText('exit 0');

  await page.getByRole('button', {name:'Русский'}).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'ru');
  await expect(page.locator('#headline')).toContainText('Комментарий остался');
  await page.setViewportSize({width:360,height:800});
  await page.locator('#play').click();
  await expect(amount).toHaveText('EUR 12,000');
  await page.clock.fastForward(5600);
  await expect(outcome).toHaveText('exit 1');
  await page.clock.fastForward(5600);
  await expect(outcome).toHaveText('exit 0');
  await expect(page.locator('#play')).toContainText('Показать по шагам');
  await expect(page.getByRole('link', {name:/Попробовать на своём процессе/})).toHaveAttribute(
    'href', 'https://github.com/Dmitry-Kov/ooxml-integrity/blob/main/docs/pilot.md');
  await page.locator('summary').click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await info.attach('attached-ru', {body:await page.screenshot({fullPage:true}), contentType:'image/png'});
  expect(requests).toEqual([url]);
});
