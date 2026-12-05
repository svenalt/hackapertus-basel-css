import { chipsThatFit } from './file-rows';

describe('chipsThatFit', () => {
  it('shows all chips when they fit in the rows', () => {
    expect(chipsThatFit([100, 100, 100], 60, 320, 8, 2)).toBe(3);
  });

  it('keeps room for the "+N" chip in the last row', () => {
    // Two chips a row: four fit, five do not; the fourth gives way to "+2".
    expect(chipsThatFit([150, 150, 150, 150, 150, 150], 60, 320, 8, 2)).toBe(3);
  });

  it('puts the "+N" chip next to a narrow chip when it fits', () => {
    expect(chipsThatFit([150, 150, 150, 100, 150], 50, 320, 8, 2)).toBe(4);
  });

  it('shows one chip per row when each is as wide as the list', () => {
    expect(chipsThatFit([320, 320, 320], 60, 320, 8, 2)).toBe(1);
  });

  it('shows nothing but "+N" when not even one chip fits beside it', () => {
    expect(chipsThatFit([320, 320, 320], 60, 320, 8, 1)).toBe(0);
  });
});
