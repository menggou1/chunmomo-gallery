import { test, expect } from '@playwright/test';
import catalog from './fixtures/public/data/albums.json' with { type: 'json' };
import { assetUrl } from '../src/data';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

test.beforeEach(async ({ page }, info) => {
  if (info.title.includes('independent images from two Releases')) return;
  await page.route(/\/releases\/download\/album-90000[12]\//, async route => {
    const url = new URL(route.request().url());
    const filename = url.pathname.split('/').at(-1)!;
    const directory = url.pathname.includes('album-900001') ? '001 光的练习' : '002 蓝色时刻';
    await route.fulfill({ body: readFileSync(join('.test-data/albums', directory, `source-${filename}`)),
      contentType: filename.endsWith('.png') ? 'image/png' : 'image/jpeg' });
  });
});

test('home requests only catalog; search, sort, categories, favorites and theme persist', async ({ page }) => {
  const indexes: string[] = [];
  const apis: string[] = [];
  page.on('request', r => { if (r.url().includes('/data/')) indexes.push(r.url()); if (r.url().includes('api.github.com')) apis.push(r.url()); });
  await page.goto('./');
  await expect(page.locator('.album-card')).toHaveCount(2);
  expect(indexes.length).toBe(1);
  expect(indexes[0]).toContain('/data/albums.json');
  await page.getByLabel('搜索相册名称或编号').fill('001');
  await expect(page.locator('.album-card')).toHaveCount(1);
  await page.getByLabel('搜索相册名称或编号').fill('蓝色');
  await expect(page.locator('.album-card h3')).toHaveText('蓝色时刻');
  await page.getByLabel('搜索相册名称或编号').fill('');
  await page.getByLabel('相册排序').selectOption('newest');
  await expect(page.locator('.album-card h3').first()).toHaveText('蓝色时刻');
  await page.getByRole('button', { name: '几何', exact: true }).click();
  await expect(page.locator('.album-card h3')).toHaveText('光的练习');
  await page.getByRole('button', { name: '几何', exact: true }).click();
  await page.getByRole('button', { name: '收藏 光的练习', exact: true }).click();
  await page.getByRole('link', { name: '我的收藏', exact: true }).click();
  await expect(page.locator('.album-card')).toHaveCount(1);
  const before = await page.locator('html').getAttribute('data-theme');
  await page.getByLabel('切换深浅色主题').click();
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', before === 'dark' ? 'light' : 'dark');
  await expect(page.locator('.album-card h3')).toHaveText('光的练习');
  expect(apis).toEqual([]);
});

test('album loads on demand, paginates, previews and records history', async ({ page }) => {
  await page.goto('./#album/900001');
  await expect(page.locator('.photo')).toHaveCount(catalog.albums[0].imageCount);
  await expect(page.locator('.photo img').first()).toHaveJSProperty('naturalWidth', 900);
  await page.getByRole('button', { name: '预览 001.jpg', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.locator('img')).toHaveJSProperty('naturalWidth', 900);
  await expect(page.getByRole('button', { name: '上一张', exact: true })).toBeDisabled();
  await page.keyboard.press('ArrowRight');
  await expect(dialog.locator('.lightbox-top')).toContainText('2 /');
  await page.keyboard.press('End');
  await expect(page.getByRole('button', { name: '下一张', exact: true })).toBeDisabled();
  await page.keyboard.press('Home');
  await expect(dialog.locator('.lightbox-top')).toContainText('1 /');
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button', { name: '预览 001.jpg', exact: true })).toBeFocused();
  await expect(page.locator('.photo')).toHaveCount(catalog.albums[0].imageCount);
  await page.getByRole('link', { name: '返回全部相册', exact: true }).click();
  await page.getByRole('link', { name: '最近浏览', exact: true }).click();
  await expect(page.locator('.album-card')).toHaveCount(1);
  await expect(page.locator('.album-card h3')).toHaveText('光的练习');
});

test('index and image failures expose working retry controls', async ({ page }) => {
  let brokenIndex = true;
  await page.route('**/data/albums.json', async route => {
    if (brokenIndex) { brokenIndex = false; await route.fulfill({ status: 503, body: 'offline' }); }
    else await route.continue();
  });
  await page.goto('./');
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByRole('button', { name: '重新加载', exact: true }).click();
  await expect(page.locator('.album-card')).toHaveCount(2);
  await page.goto('about:blank');
  let fail = true;
  await page.route('**/releases/download/album-900001/001.jpg*', async route => {
    if (fail && page.url().includes('#album/')) { fail = false; await route.abort(); } else await route.continue();
  });
  await page.goto('./#album/900001');
  const frame = page.locator('.photo .image-frame').first();
  await expect(frame.getByRole('button', { name: '重试图片' })).toBeVisible();
  await frame.getByRole('button', { name: '重试图片' }).click();
  await expect(frame.locator('img')).toHaveJSProperty('naturalWidth', 900);
  await expect(frame).not.toHaveClass(/failed/);
});

test('independent images from two Releases decode concurrently', async ({ page }) => {
  await page.goto('./');
  const urls = ['album-900001', 'album-900002'].flatMap(tag => ['001.jpg', '002.jpg', '003.png']
    .map(filename => assetUrl(catalog.repository, tag, filename)));
  const result = await page.evaluate(async list => Promise.all(list.map(async url => {
    const image = new Image(); image.src = url; await image.decode();
    return { url, width: image.naturalWidth, height: image.naturalHeight };
  })), urls);
  expect(new Set(result.map(r => r.url)).size).toBe(6);
  expect(result.every(r => r.width >= 900 && r.height >= 800)).toBe(true);
});

test('responsive layout and screenshots', async ({ page }, info) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('./');
  await expect(page.locator('.album-card img').first()).toHaveJSProperty('naturalWidth', 900);
  await page.locator('.album-card').last().scrollIntoViewIfNeeded();
  await expect(page.locator('.image-frame.loading')).toHaveCount(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: `test-results/${info.project.name}-home.png`, fullPage: true });
  await page.getByLabel('切换深浅色主题').click();
  await page.screenshot({ path: `test-results/${info.project.name}-theme.png`, fullPage: true });
  expect(errors).toEqual([]);
});

test('offscreen images are deferred until scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 320 });
  const requested = new Set<string>();
  page.on('request', request => { if (request.url().includes('/releases/download/')) requested.add(request.url().split('?')[0]); });
  await page.goto('./#album/900001');
  await expect(page.locator('.photo img').first()).toHaveJSProperty('naturalWidth', 900);
  const last = page.locator('.photo img').nth(11);
  await expect(last).not.toHaveAttribute('src');
  expect(requested.has(assetUrl(catalog.repository, 'album-900001', '012.jpg'))).toBe(false);
  await last.scrollIntoViewIfNeeded();
  await expect(last).toHaveJSProperty('naturalWidth', 1200);
});

test('stalled image requests show retry and recover', async ({ page }) => {
  await page.clock.install();
  await page.route('**/releases/download/album-900001/001.jpg*', async route => {
    if (!new URL(route.request().url()).searchParams.has('retry')) return;
    await route.fulfill({ body: readFileSync('.test-data/albums/001 光的练习/source-001.jpg'), contentType: 'image/jpeg' });
  });
  await page.goto('./#album/900001');
  const frame = page.locator('.photo .image-frame').first();
  await expect(frame.locator('img')).toHaveAttribute('src');
  await page.clock.fastForward(31000);
  await expect(frame.getByRole('button', { name: '重试图片' })).toBeVisible();
  await frame.getByRole('button', { name: '重试图片' }).click();
  await expect(frame.locator('img')).toHaveJSProperty('naturalWidth', 900);
  await expect(frame).not.toHaveClass(/failed|loading/);
});
