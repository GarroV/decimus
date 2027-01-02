import { describe, expect, it } from 'vitest';
import { reading } from './contracts';
import { en, ru } from './copy';

describe('oversight boundary', () => {
  it('rejects malformed transport data', () => {
    expect(() => reading({ source: {}, state: { coverage: 'checked' } })).toThrow();
  });
  it('provides identical copy structure for host registry integration', () => {
    expect(Object.keys(ru).sort()).toEqual(Object.keys(en).sort());
    expect(Object.keys(ru.status).sort()).toEqual(Object.keys(en.status).sort());
    expect(Object.keys(ru.coverage).sort()).toEqual(Object.keys(en.coverage).sort());
  });
});
