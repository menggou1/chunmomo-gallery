import { test, expect, type Locator, type TestInfo } from '@playwright/test';
import { parseCatalog } from '../src/data';

async function ready(frame: Locator, info: TestInfo) {
  let retries = 0;
  await expect.poll(async () => {
    const retry = frame.getByRole('button', { name: '重试图片' });
    if (retries < 1 && await retry.isVisible()) {
      retries++;
      info.annotations.push({ type: 'image-retry', description: await frame.locator('img').getAttribute('alt') ?? '' });
      await retry.click();
    }
    return frame.evaluate(el => {
      const image = el.querySelector('img')!;
      return image.complete && image.naturalWidth > 0 && !el.classList.contains('loading') && !el.classList.contains('failed');
    });
  }, { timeout: 90000, intervals: [200, 500, 1000] }).toBe(true);
}

test('production contains only real albums and compact required controls', async ({ page }, info) => {
  test.setTimeout(240000);
  const catalog = parseCatalog(await (await page.request.get('data/albums.json')).json());
  await page.goto('./');
  await expect(page.locator('.brand')).toHaveText('Chunmomo Gallery');
  await expect(page.locator('.toolbar [role="status"]')).toHaveText(
    `${catalog.albums.length} 本相册 · ${catalog.albums.reduce((sum, album) => sum + album.imageCount, 0)} 张图片`);
  await expect(page.locator('.hero,.brand-mark,.collection-note')).toHaveCount(0);
  expect(catalog.albums.every(a => !a.tags.includes('合成作品') && Number(a.id) < 900000)).toBe(true);
  await expect(page.locator('.filter')).toHaveCount(new Set(catalog.albums.flatMap(a => a.tags)).size);
  await expect(page.locator('.footer a')).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (catalog.albums.length) {
    const first = page.locator('.album-card').first();
    await expect(first).toBeInViewport();
    await ready(first.locator('.image-frame'), info);
    for (const image of await page.locator('.album-card img').all()) {
      const box = await image.boundingBox();
      if (box && box.y < page.viewportSize()!.height && box.y + box.height > 0) {
        await ready(image.locator('..'), info);
      }
    }
    expect(await first.locator('img').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    if (info.project.name !== 'mobile') {
      const columns = await page.locator('.album-grid').evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length);
      expect(columns).toBe(6);
      const viewport = page.viewportSize()!;
      await page.setViewportSize({ width: 940, height: 709 });
      expect(await page.locator('.album-grid').evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(6);
      await page.setViewportSize(viewport);
    }
  } else await expect(page.getByText('暂无相册', { exact: true })).toBeVisible();
  await page.screenshot({ path: `test-results/production-${info.project.name}-home.png`, fullPage: false });
  await page.getByLabel('切换深浅色主题').click();
  await page.screenshot({ path: `test-results/production-${info.project.name}-theme.png`, fullPage: false });
});

test('real data search, sorting, favorites, history, aspect ratio and preview', async ({ page }, info) => {
  test.setTimeout(240000);
  await page.addInitScript(() => {
    localStorage.setItem('chunmomo:v1:favorites', '["001","002"]');
    localStorage.setItem('chunmomo:v1:history', '[{"id":"002","visitedAt":"2026-11-01T00:00:00Z"}]');
  });
  const catalog = parseCatalog(await (await page.request.get('data/albums.json')).json());
  test.skip(!catalog.albums.length, 'No authorized real resources published');
  const album = catalog.albums[0];
  await page.goto('./');
  await page.getByLabel('搜索相册名称或编号').fill(album.name);
  await expect(page.locator('.album-card')).toHaveCount(1);
  const cover = page.locator('.album-card .image-frame').first();
  await ready(cover, info);
  await page.getByLabel('搜索相册名称或编号').fill('');
  await page.getByLabel('相册排序').selectOption('newest');
  await expect(page.locator('.album-number').first()).toHaveText(catalog.albums.at(-1)!.id);
  await page.getByLabel('搜索相册名称或编号').fill(album.name);
  await page.getByRole('button', { name: `收藏 ${album.name}`, exact: true }).click();
  await page.getByRole('link', { name: '我的收藏', exact: true }).click();
  await expect(page.locator('.album-card')).toHaveCount(1);
  await page.getByRole('link', { name: `打开相册 ${album.name}`, exact: true }).click();
  await expect(page.locator('.photo')).toHaveCount(album.imageCount);
  await expect(page.locator('.album-heading .album-number')).toHaveText(album.id);
  await expect(page.locator('.album-heading h1')).toHaveText(album.name);
  await expect(page.locator('.album-heading .muted')).toHaveText(`${album.imageCount} 张图片`);
  await expect(page.locator('.header')).toBeHidden();
  await expect(page.locator('.provenance,figcaption,.album-heading .favorite')).toHaveCount(0);
  const image = page.locator('.photo img').first();
  await ready(image.locator('..'), info);
  const ratios = await image.evaluate((i: HTMLImageElement) => ({ natural: i.naturalWidth / i.naturalHeight, rendered: i.width / i.height }));
  expect(ratios.rendered).toBeCloseTo(ratios.natural, 1);
  await page.screenshot({ path: `test-results/production-${info.project.name}-album.png`, fullPage: false });
  await page.locator('.open-photo').first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  if (album.imageCount > 1) {
    await page.getByRole('button', { name: '下一张', exact: true }).click();
    await expect(page.locator('.lightbox-top')).toContainText('2 /');
  }
  await ready(page.getByRole('dialog').locator('.image-frame'), info);
  await page.screenshot({ path: `test-results/production-${info.project.name}-preview.png`, fullPage: false });
  await page.getByRole('button', { name: '关闭', exact: true }).click();
  await page.getByRole('link', { name: '返回全部相册', exact: true }).click();
  await page.getByRole('link', { name: '最近浏览', exact: true }).click();
  await expect(page.locator('.album-card')).toHaveCount(1);
  await expect(page.locator('.album-card h3')).toHaveText(album.name);
});
