import { test, expect } from '@playwright/test';

test('search the dated index by contributor, outcome and topic without contacting GitHub', async ({page}) => {
  const requests = [];
  page.on('request', request => requests.push(request.url()));
  await page.goto('/adoption/');
  const rows = page.locator('#threads tbody tr:visible');
  const search = page.getByRole('searchbox');
  const count = page.getByRole('status');
  const role = page.getByRole('combobox', {name:'Kovalev’s role'});
  const state = page.getByRole('combobox', {name:'Status', exact:true});
  await expect(page.locator('#scenarios a.exact')).toHaveCount(7);
  await expect(page.locator('#scenarios a.changed')).toHaveCount(3);
  await expect(rows).toHaveCount(8);
  await expect(count).toContainText('8 of 53');
  await expect(rows.locator('.author')).toHaveText(Array(8).fill('Dmitry-Kov'));

  await page.getByRole('button', {name:'Show all 53 discussions'}).press('Enter');
  await expect(rows).toHaveCount(53);
  await expect(rows.nth(8).locator('th > a')).toBeFocused();
  await expect(rows.locator('.comments a')).toHaveCount(24);
  await role.selectOption('pr');
  await state.selectOption('merged');
  await expect(rows).toHaveCount(5);
  await search.fill('Adeu');
  await expect(rows).toHaveCount(4);
  await search.fill('Pandoc');
  await expect(count).toContainText('No matches');
  await expect(page.locator('#threads')).toBeHidden();
  await state.selectOption('closed_unmerged');
  await expect(count).toHaveText('1 discussion');
  await expect(rows.locator('th > a')).toHaveAttribute('href', 'https://github.com/jgm/pandoc/pull/12240');
  await expect(rows.locator('.state')).toHaveText('Closed without merge');

  await page.getByRole('button', {name:'Reset'}).click();
  await expect(search).toBeFocused();
  await expect(rows).toHaveCount(8);
  await role.selectOption('comment');
  await expect(rows).toHaveCount(10);
  await search.fill('docxcompose 1');
  await expect(rows.locator('th > a')).toHaveText('4teamwork/docxcompose · Issue #101');
  await search.fill('  IBIS   #419 ');
  await search.press('Enter');
  await expect(rows).toHaveCount(1);
  await expect(rows.locator('.author')).toHaveText('masanork');
  await expect(rows.locator('.comments a')).toHaveAttribute('href',
    'https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7650262148');
  await search.clear();
  await role.selectOption('issue');
  await expect(rows).toHaveCount(18);
  await role.selectOption('related');
  await expect(rows).toHaveCount(17);
  await expect(rows.locator('.comments a')).toHaveCount(0);
  expect(requests.sort()).toEqual(['', 'adoption.css', 'adoption.js', '../style.css']
    .map(path => new URL(path, page.url()).href).sort());
});

test('all records and source links fit a narrow screen without JavaScript', async ({browser, baseURL}) => {
  const page = await browser.newPage({baseURL, javaScriptEnabled:false, viewport:{width:320,height:800}});
  try {
    await page.goto('/');
    await page.getByRole('link', {name:'Adoption', exact:true}).click();
    await expect(page).toHaveURL(new URL('/adoption/', baseURL).href);
    await expect(page.locator('#filters')).toBeHidden();
    await expect(page.locator('#more')).toBeHidden();
    await expect(page.locator('#threads tbody tr:visible')).toHaveCount(53);
    await expect(page.locator('#threads .comments a:visible')).toHaveCount(24);
    for (const width of [320, 390, 741, 1280]) {
      await page.setViewportSize({width, height:800});
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
    await page.getByRole('link', {name:'Back to top', exact:false}).click();
    await expect(page).toHaveURL(/#top$/);
  } finally {
    await page.close();
  }
});
