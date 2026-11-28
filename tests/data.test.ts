import { describe, expect, it } from 'vitest';
import { assetUrl, parseAlbum, parseCatalog, selectAlbums } from '../src/data';
import catalog from '../public/data/albums.json' with { type: 'json' };
import album from '../public/data/albums/001.json' with { type: 'json' };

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
    expect(selectAlbums(list, '001', '', 'oldest').map(a => a.id)).toEqual(['001']);
    expect(selectAlbums(list, '蓝色', '', 'oldest')[0].id).toBe('002');
    expect(selectAlbums(list, '', '色彩', 'oldest').length).toBe(1);
    expect(selectAlbums(list, '', '', 'newest')[0].id).toBe('002');
  });
});
