import Ajv from 'ajv';
import catalogSchema from '../schemas/albums.schema.json' with { type: 'json' };
import albumSchema from '../schemas/album.schema.json' with { type: 'json' };

export interface Provenance { redistributable: true; source: string; license: string; author: string; evidence: string }
export interface AlbumSummary {
  id: string; name: string; releaseTag: string; cover: string; imageCount: number;
  totalBytes: number; tags: string[]; provenance: Provenance;
}
export interface Picture {
  filename: string; order: number; width: number; height: number; bytes: number;
  sha256: string; format: 'jpg' | 'png' | 'webp' | 'gif' | 'avif';
}
export interface Album extends AlbumSummary { schemaVersion: 1; images: Picture[] }
export interface Catalog { schemaVersion: 1; updatedAt: string; repository: string; albums: AlbumSummary[] }
const ajv = new Ajv({ strict: false });
const catalogCheck = ajv.compile<Catalog>(catalogSchema);
const albumCheck = ajv.compile<Album>(albumSchema);

export function assetUrl(repository: string, tag: string, filename: string): string {
  if (!/^[\w.-]+\/[\w.-]+$/.test(repository) || !/^album-\d{3,}$/.test(tag)
      || !/^\d{3,}\.(jpg|png|webp|gif|avif)$/.test(filename)) throw new Error('资源地址格式不正确');
  return `https://github.com/${repository}/releases/download/${encodeURIComponent(tag)}/${encodeURIComponent(filename)}`;
}

export function parseCatalog(value: unknown): Catalog {
  if (!catalogCheck(value)) throw new Error('相册索引格式不兼容，请更新应用或联系维护者');
  const ids = value.albums.map(a => a.id);
  if (new Set(ids).size !== ids.length || value.albums.some(a => a.releaseTag !== `album-${a.id}`))
    throw new Error('相册索引包含重复编号或错误标签');
  return value;
}

export function parseAlbum(value: unknown, summary: AlbumSummary): Album {
  if (!albumCheck(value)) throw new Error('图片索引格式不兼容');
  for (const key of ['id', 'name', 'releaseTag', 'cover', 'imageCount', 'totalBytes', 'tags', 'provenance'] as const)
    if (JSON.stringify(value[key]) !== JSON.stringify(summary[key])) throw new Error('相册索引与总索引不一致');
  const numbers = value.images.map(i => Number(i.filename.split('.')[0]));
  if (new Set(numbers).size !== numbers.length || value.images.length !== value.imageCount
      || value.images.reduce((n, i) => n + i.bytes, 0) !== value.totalBytes
      || !value.images.some(i => i.filename === value.cover)
      || value.images.some((i, n) => i.format !== i.filename.split('.')[1] || i.order !== Number(i.filename.split('.')[0])
        || (n > 0 && i.order <= value.images[n - 1].order)))
    throw new Error('图片索引内容不一致');
  return value;
}

export async function loadJson(path: string): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(`${import.meta.env.BASE_URL}data/${path}`, { signal: controller.signal, cache: 'no-cache' });
    if (!response.ok) throw new Error(`索引暂时无法加载（${response.status}）`);
    return await response.json();
  } finally { clearTimeout(timer); }
}

export function selectAlbums(albums: AlbumSummary[], query: string, tag: string, sort: string): AlbumSummary[] {
  const term = query.trim().toLocaleLowerCase();
  return albums.filter(a => (!term || `${a.id} ${a.name}`.toLocaleLowerCase().includes(term))
    && (!tag || a.tags.includes(tag))).sort((a, b) => sort === 'name'
      ? a.name.localeCompare(b.name, 'zh-CN') : sort === 'count' ? b.imageCount - a.imageCount || Number(a.id) - Number(b.id)
        : sort === 'newest' ? Number(b.id) - Number(a.id) : Number(a.id) - Number(b.id));
}
