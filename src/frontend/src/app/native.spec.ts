import { TEXT_SCALE, textScale } from './native';

describe('textScale', () => {
  it('is 1 at the standard iPhone text size and follows larger and smaller ones', () => {
    expect(textScale(17)).toBe(1);
    expect(textScale(19)).toBeCloseTo(19 / 17);
    expect(textScale(15)).toBeCloseTo(15 / 17);
  });

  it('stays within its bounds, and is 1 when the size is unknown', () => {
    expect(textScale(40)).toBe(TEXT_SCALE.max);
    expect(textScale(10)).toBe(TEXT_SCALE.min);
    expect(textScale(NaN)).toBe(1);
  });
});
