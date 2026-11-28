import './style.css';
import { assetUrl, loadJson, parseAlbum, parseCatalog, selectAlbums, type Album, type AlbumSummary, type Catalog } from './data';
import { favorites, history, saveTheme, theme, toggleFavorite, visit } from './storage';
import { button, element, imageFrame, pruneImages } from './ui';

const app = document.querySelector<HTMLDivElement>('#app')!;
document.documentElement.dataset.theme = theme();
const header = element('header', 'header');
const brand = element('a', 'brand'); brand.href = '#';
brand.append(element('span', 'brand-mark', 'c.'), element('span', '', 'chunmomo'));
const nav = element('nav', 'nav'); nav.setAttribute('aria-label', '主导航');
const all = element('a', 'nav-link', '全部相册'); all.href = '#';
const saved = element('a', 'nav-link', '我的收藏'); saved.href = '#favorites';
const recent = element('a', 'nav-link', '最近浏览'); recent.href = '#history';
const themeButton = button('切换主题', () => {
  const value = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = value; saveTheme(value);
}, 'theme-button'); themeButton.setAttribute('aria-label', '切换深浅色主题');
nav.append(all, saved, recent, themeButton); header.append(brand, nav);
const main = element('main'); main.id = 'main';
const footer = element('footer', 'footer');
footer.append(element('span', '', 'CHUNMOMO GALLERY'), element('span', '', '画面之间，留一点想象。'));
const source = element('a', '', '源码与版权'); source.href = 'https://github.com/menggou1/chunmomo-gallery';
footer.append(source);
const skip = element('a', 'skip-link', '跳到内容'); skip.href = '#main';
app.append(skip, header, main, footer);
let catalog: Catalog;
let generation = 0;
let closePreview: (() => void) | undefined;
let query = '', tag = '', sort = 'oldest';

function failure(error: unknown, retry: () => void) {
  const box = element('div', 'message'); box.setAttribute('role', 'alert');
  box.append(element('h2', '', '暂时无法展示'), element('p', '', error instanceof Error ? error.message : '网络连接出现问题'),
    button('重新加载', retry, 'primary'));
  main.replaceChildren(box);
}

function favoriteButton(album: AlbumSummary): HTMLButtonElement {
  const control = button('', () => {
    toggleFavorite(album.id); update();
  }, 'favorite');
  function update() {
    const active = favorites().includes(album.id);
    control.textContent = active ? '♥' : '♡';
    control.setAttribute('aria-label', `${active ? '取消收藏' : '收藏'} ${album.name}`);
    control.setAttribute('aria-pressed', String(active));
  }
  update(); return control;
}

function renderCatalog(mode: string) {
  const hero = element('section', 'hero');
  const intro = element('div', 'hero-copy');
  intro.append(element('p', 'eyebrow', 'A LITTLE SPACE FOR INSPIRATION'),
    element('h1', '', mode === 'favorites' ? '喜欢的，都在这里。' : mode === 'history' ? '重逢那些画面。' : '在画面之间，\n慢下来。'),
    element('p', 'hero-description', mode === 'favorites' ? '属于你的灵感收藏，保存在当前设备。'
      : mode === 'history' ? '最近打开的相册，随时接着看。' : '收集光影、色彩与偶然的灵感。\n让每一次停留，都有所发现。'));
  const visual = element('div', 'hero-art'); visual.setAttribute('aria-hidden', 'true');
  visual.append(element('div', 'art-orbit'), element('div', 'art-sun'), element('div', 'art-line'),
    element('span', 'art-caption', 'THE ART OF NOTICING'));
  hero.append(intro, visual);
  const section = element('section', 'collection'); section.setAttribute('aria-label', '相册列表');
  const heading = element('div', 'section-heading');
  const title = element('h2', '', mode === 'favorites' ? '我的收藏' : mode === 'history' ? '最近浏览' : '探索相册');
  const total = element('span', 'muted'); heading.append(title, total);
  const toolbar = element('div', 'toolbar');
  const searchLabel = element('label', 'search'); searchLabel.append(element('span', '', '搜索'));
  const search = element('input'); search.type = 'search'; search.placeholder = '相册名称或编号';
  search.setAttribute('aria-label', '搜索相册名称或编号'); search.value = query; searchLabel.append(search);
  const sortLabel = element('label', 'select-label', '排序');
  const order = element('select'); order.setAttribute('aria-label', '相册排序');
  for (const [value, label] of [['oldest', '编号升序'], ['newest', '编号降序'], ['name', '名称排序'], ['count', '图片数量']]) {
    const option = element('option', '', label); option.value = value; order.append(option);
  }
  order.value = sort; sortLabel.append(order); toolbar.append(searchLabel, sortLabel);
  const filters = element('div', 'filters'); filters.setAttribute('aria-label', '分类筛选');
  const grid = element('div', 'album-grid');
  const more = button('加载更多相册', () => { limit += 12; update(); }, 'load-more');
  let limit = 12;
  const tags = ['', ...new Set(catalog.albums.flatMap(a => a.tags))];
  const filterButtons = tags.map(value => {
    const control = button(value || '全部', () => {
      tag = value; limit = 12; update();
      filterButtons.forEach((b, i) => b.setAttribute('aria-pressed', String(tags[i] === tag)));
    }, 'filter');
    control.setAttribute('aria-pressed', String(value === tag)); filters.append(control); return control;
  });
  function update() {
    const eligible = catalog.albums.filter(a => mode === 'favorites' ? favorites().includes(a.id)
      : mode === 'history' ? history().some(h => h.id === a.id) : true);
    let selected = selectAlbums(eligible, query, tag, sort);
    if (mode === 'history' && sort === 'oldest') {
      const ids = history().map(h => h.id); selected = selected.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));
    }
    total.textContent = `${selected.length} 本相册 · ${selected.reduce((n, a) => n + a.imageCount, 0)} 张图片`;
    grid.replaceChildren();
    pruneImages();
    for (const album of selected.slice(0, limit)) {
      const card = element('article', 'album-card');
      const link = element('a', 'cover-link'); link.href = `#album/${album.id}`;
      link.setAttribute('aria-label', `打开相册 ${album.name}`);
      link.append(imageFrame(assetUrl(catalog.repository, album.releaseTag, album.cover), album.name));
      const overlay = element('div', 'cover-overlay');
      overlay.append(element('span', 'album-number', album.id), element('span', 'picture-count', `${album.imageCount} 张`));
      const info = element('div', 'card-info');
      const text = element('div'); text.append(element('h3', '', album.name), element('p', 'muted', album.tags.join(' / ')));
      info.append(text, favoriteButton(album));
      card.append(link, overlay, info); grid.append(card);
    }
    if (!selected.length) grid.append(element('p', 'empty', '这里暂时没有相册。试试其他搜索或分类。'));
    more.hidden = selected.length <= limit;
  }
  search.oninput = () => { query = search.value; limit = 12; update(); };
  order.onchange = () => { sort = order.value; update(); };
  section.append(heading, toolbar, filters, grid, more);
  const notice = element('p', 'collection-note', '当前展示原创合成作品，用于图库功能与图片交付验收。第三方资源仅在授权确认后收录。');
  section.append(notice); main.replaceChildren(hero, section); update();
}

async function renderAlbum(id: string, current: number) {
  const summary = catalog.albums.find(a => a.id === id);
  if (!summary) { failure(new Error('找不到这个相册'), () => { location.hash = ''; }); return; }
  main.replaceChildren(element('p', 'message', '正在打开相册…'));
  try {
    const album = parseAlbum(await loadJson(`albums/${id}.json`), summary);
    if (current !== generation) return;
    visit(id);
    const heading = element('section', 'album-heading');
    const back = element('a', 'back-link', '返回全部相册'); back.href = '#';
    heading.append(back, element('p', 'eyebrow', `ALBUM ${album.id}`), element('h1', '', album.name),
      element('p', 'muted', `${album.imageCount} 张图片 · ${(album.totalBytes / 1024 / 1024).toFixed(1)} MB · ${album.tags.join(' / ')}`),
      favoriteButton(album));
    const provenance = element('details', 'provenance');
    provenance.append(element('summary', '', '来源与授权'),
      element('p', '', `${album.provenance.author} · ${album.provenance.license}`),
      element('p', '', album.provenance.source), element('p', '', album.provenance.evidence));
    const grid = element('div', 'photo-grid'); grid.setAttribute('aria-label', '相册图片');
    let shown = 0;
    const more = button('加载更多图片', append, 'load-more');
    function append() {
      const end = Math.min(shown + 12, album.images.length);
      for (; shown < end; shown++) {
        const index = shown, picture = album.images[index];
        const figure = element('figure', 'photo');
        const frame = imageFrame(assetUrl(catalog.repository, album.releaseTag, picture.filename),
          `${album.name} · ${picture.filename}`, picture.width, picture.height);
        const open = button(`预览 ${picture.filename}`, () => preview(album, index, open), 'open-photo');
        figure.append(frame, open, element('figcaption', 'muted', `${picture.filename} · ${picture.width} × ${picture.height}`));
        grid.append(figure);
      }
      more.hidden = shown >= album.images.length;
    }
    append(); main.replaceChildren(heading, provenance, grid, more);
  } catch (error) { if (current === generation) failure(error, () => { void route(); }); }
}

function preview(album: Album, start: number, opener: HTMLElement) {
  closePreview?.();
  let index = start;
  const dialog = element('dialog', 'lightbox'); dialog.setAttribute('aria-label', '大图预览');
  const top = element('div', 'lightbox-top');
  const counter = element('span'); counter.setAttribute('aria-live', 'polite');
  const close = button('关闭', () => dialog.close()); top.append(counter, close);
  const stage = element('div', 'lightbox-stage');
  const controls = element('div', 'lightbox-controls');
  const previous = button('上一张', () => move(-1));
  const next = button('下一张', () => move(1));
  controls.append(previous, next); dialog.append(top, stage, controls);
  function update() {
    const picture = album.images[index];
    counter.textContent = `${album.name} · ${index + 1} / ${album.images.length}`;
    previous.disabled = index === 0; next.disabled = index === album.images.length - 1;
    stage.replaceChildren(imageFrame(assetUrl(catalog.repository, album.releaseTag, picture.filename),
      `${album.name} · ${picture.filename}`, picture.width, picture.height, true));
  }
  function move(step: number) { index = Math.max(0, Math.min(album.images.length - 1, index + step)); update(); }
  dialog.onkeydown = event => {
    if (event.key === 'ArrowLeft') { event.preventDefault(); move(-1); }
    if (event.key === 'ArrowRight') { event.preventDefault(); move(1); }
    if (event.key === 'Home') { event.preventDefault(); index = 0; update(); }
    if (event.key === 'End') { event.preventDefault(); index = album.images.length - 1; update(); }
  };
  let touchStart = 0;
  stage.ontouchstart = event => { touchStart = event.changedTouches[0].clientX; };
  stage.ontouchend = event => {
    const distance = event.changedTouches[0].clientX - touchStart;
    if (Math.abs(distance) > 50) move(distance > 0 ? -1 : 1);
  };
  dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
  dialog.onclose = () => { dialog.remove(); document.body.classList.remove('preview-open'); closePreview = undefined; opener?.focus(); };
  closePreview = () => dialog.close();
  document.body.append(dialog); document.body.classList.add('preview-open'); update(); dialog.showModal(); close.focus();
}

async function route() {
  closePreview?.();
  const current = ++generation;
  main.replaceChildren(); pruneImages();
  const path = location.hash.slice(1);
  for (const link of [all, saved, recent]) {
    if (link.hash.slice(1) === path || (link === all && !path)) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (path.startsWith('album/')) await renderAlbum(path.slice(6), current);
  else renderCatalog(path);
  window.scrollTo(0, 0);
}
async function boot() {
  main.replaceChildren(element('p', 'message', '正在整理画面…'));
  try { catalog = parseCatalog(await loadJson('albums.json')); await route(); }
  catch (error) { failure(error, () => { void boot(); }); }
}
window.addEventListener('hashchange', () => { if (catalog) void route(); });
void boot();
