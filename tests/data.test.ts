import { describe, expect, it } from 'vitest';
import { assetUrl, parseAlbum, parseCatalog, selectAlbums } from '../src/data';
import catalog from './fixtures/public/data/albums.json' with { type: 'json' };
import album from './fixtures/public/data/albums/900001.json' with { type: 'json' };

describe('static data boundary', () => {
  it('constructs asset URLs and rejects untrusted paths', () => {
    expect(assetUrl('owner/repo', 'album-001', '003.png')).toBe('https://github.com/owner/repo/releases/download/album-001/003.png');
    expect(() => assetUrl('owner/repo', 'album-001', '../secret.jpg')).toThrow();
  });
  it('accepts the published contracts and rejects future versions', () => {
    const parsed = parseCatalog(catalog);
    expect(parseAlbum(album, parsed.albums[0]).images.length).toBeGreaterThan(0);
    expect(() => parseCatalog({ ...catalog, schemaVersion: 2 })).toThrow();
    expect(() => parseAlbum({ ...album, totalBytes: 1 }, parsed.albums[0])).toThrow();
  });
  it('searches original names/numbers, filters and sorts', () => {
    const list = parseCatalog(catalog).albums;
    expect(selectAlbums(list, '900001', '', 'oldest').map(a => a.id)).toEqual(['900001']);
    expect(selectAlbums(list, '蓝色', '', 'oldest')[0].id).toBe('900002');
    expect(selectAlbums(list, '', '色彩', 'oldest').length).toBe(1);
    expect(selectAlbums(list, '', '', 'newest')[0].id).toBe('900002');
  });
  it('keeps display order independent from immutable attachment numbering', () => {
    const value = structuredClone(album);
    [value.images[1], value.images[2]] = [value.images[2], value.images[1]];
    value.images.forEach((image, index) => { image.order = index + 1; });
    expect(parseAlbum(value, parseCatalog(catalog).albums[0]).images[1].filename).toBe('003.png');
  });
});
