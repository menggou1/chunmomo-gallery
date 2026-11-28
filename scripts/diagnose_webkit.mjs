// Real network diagnostics only: no routing, response substitution or changed app timeouts.
import { webkit, expect } from '@playwright/test';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

const base = 'https://menggou1.github.io/chunmomo-gallery/';
const album = JSON.parse(readFileSync('public/data/albums/002.json', 'utf8'));
const image = album.images.find(i => i.filename === album.cover);
const url = `https://github.com/menggou1/chunmomo-gallery/releases/download/album-002/${album.cover}`;
const reportPath = process.argv[2] || '.gallery/webkit-cover-diagnostic.json';
mkdirSync(dirname(reportPath), { recursive: true });
const report = { startedAt: new Date().toISOString(), target: url, expected: image,
  timeoutMilliseconds: 90000, maxTrials: 3, appRetriesPerTrial: 1, trials: [], allPassed: false };
const save = () => writeFileSync(reportPath, JSON.stringify(report, null, 2) + '\n');
function safe(value) { const u = new URL(value); return u.origin + u.pathname; }
function target(request) {
  for (let current = request; current; current = current.redirectedFrom()) {
    if (safe(current.url()) === url) return true;
  }
  return false;
}
const browser = await webkit.launch();
try {
  for (let trial = 1; trial <= 3; trial++) {
    for (const mode of ['application', 'native-image']) {
      const record = { trial, mode, startedAt: new Date().toISOString(), network: [], dom: [], retries: 0, passed: false };
      const context = await browser.newContext({ viewport: { width: 1280, height: 720 } });
      const page = await context.newPage();
      const pending = [];
      await context.tracing.start({ screenshots: true, snapshots: true });
      await page.addInitScript(() => {
        window.__coverEvents = [];
        const relevant = img => (img.currentSrc || img.src).includes('/album-002/001.webp');
        const record = (kind, img, error) => {
          if (relevant(img)) window.__coverEvents.push({ kind, at: performance.now(),
            width: img.naturalWidth, height: img.naturalHeight, complete: img.complete,
            className: img.parentElement?.className, error });
        };
        const decode = HTMLImageElement.prototype.decode;
        HTMLImageElement.prototype.decode = function () {
          record('decode.start', this);
          return decode.call(this).then(value => { record('decode.success', this); return value; },
            error => { record('decode.error', this, error.name); throw error; });
        };
        for (const kind of ['load', 'error']) document.addEventListener(kind, event => {
          if (event.target instanceof HTMLImageElement) record(kind, event.target);
        }, true);
      });
      page.on('request', request => {
        if (target(request)) record.network.push({ kind: 'request', at: Date.now(), url: safe(request.url()),
          redirectedFrom: request.redirectedFrom() ? safe(request.redirectedFrom().url()) : null });
      });
      page.on('response', response => {
        if (!target(response.request())) return;
        const event = { kind: 'response', at: Date.now(), url: safe(response.url()), status: response.status() };
        record.network.push(event);
        if (response.status() === 200) pending.push((async () => {
          try {
            const body = await response.body();
            event.bytes = body.length;
            event.sha256 = createHash('sha256').update(body).digest('hex');
            event.matchesIndex = event.sha256 === image.sha256 && body.length === image.bytes;
          } catch (error) { event.bodyError = error.message.split('\n')[0]; }
        })());
      });
      page.on('requestfailed', request => {
        if (target(request)) record.network.push({ kind: 'requestfailed', at: Date.now(),
          url: safe(request.url()), error: request.failure()?.errorText });
      });
      page.on('requestfinished', request => {
        if (target(request)) record.network.push({ kind: 'requestfinished', at: Date.now(), url: safe(request.url()) });
      });
      try {
        if (mode === 'application') {
          await page.goto(base);
          const card = page.locator('.album-card').filter({ has: page.locator('.album-number', { hasText: /^002$/ }) });
          const frame = card.locator('.image-frame');
          await expect(card).toBeVisible();
          await expect.poll(async () => {
            const retry = frame.getByRole('button', { name: '重试图片' });
            if (record.retries < 1 && await retry.isVisible()) {
              record.retries++;
              record.network.push({ kind: 'ui-retry', at: Date.now() });
              await retry.click();
            }
            return frame.evaluate(el => {
              const i = el.querySelector('img');
              return i.complete && i.naturalWidth > 0 && !el.classList.contains('loading') && !el.classList.contains('failed');
            });
          }, { timeout: 90000, intervals: [200, 500, 1000] }).toBe(true);
          record.dimensions = await frame.locator('img').evaluate(i => ({ width: i.naturalWidth, height: i.naturalHeight }));
        } else {
          // Same origin, without the app's image loader or IntersectionObserver.
          await page.goto(base + 'data/manifest.json');
          record.dimensions = await page.evaluate(({ url }) => new Promise((resolve, reject) => {
            const img = new Image();
            const timer = setTimeout(() => reject(new Error('Native image timeout after 90000ms')), 90000);
            img.onload = async () => {
              try { await img.decode(); clearTimeout(timer); resolve({ width: img.naturalWidth, height: img.naturalHeight }); }
              catch (error) { clearTimeout(timer); reject(error); }
            };
            img.onerror = () => { clearTimeout(timer); reject(new Error('Native image error event')); };
            document.body.append(img); img.src = url;
          }), { url });
        }
        expect(record.dimensions).toEqual({ width: image.width, height: image.height });
        record.dom = await page.evaluate(() => window.__coverEvents);
        expect(record.dom.some(event => event.kind === 'load')).toBe(true);
        expect(record.dom.some(event => event.kind === 'decode.success')).toBe(true);
        await Promise.allSettled(pending);
        expect(record.network.some(event => event.status === 200 && event.matchesIndex)).toBe(true);
        record.passed = true;
      } catch (error) {
        record.error = error.message.replace(/\u001b\[[0-9;]*m/g, '');
        record.dom = await page.evaluate(() => window.__coverEvents).catch(() => []);
      } finally {
        await page.screenshot({ path: `.gallery/webkit-trial-${trial}-${mode}.png` }).catch(() => {});
        await context.tracing.stop({ path: `.gallery/webkit-trial-${trial}-${mode}.zip` });
        await context.close();
        await Promise.allSettled(pending);
        record.finishedAt = new Date().toISOString();
        report.trials.push(record); save();
        console.log({ trial, mode, passed: record.passed, retries: record.retries,
          statuses: record.network.filter(e => e.kind === 'response').map(e => e.status),
          failures: record.network.filter(e => e.kind === 'requestfailed'), error: record.error });
      }
    }
  }
} finally { await browser.close(); }
report.allPassed = report.trials.length === 6 && report.trials.every(trial => trial.passed);
report.finishedAt = new Date().toISOString(); save();
if (!report.allPassed) process.exitCode = 1;
