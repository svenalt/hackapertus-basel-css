import { encodeWav, joinAudio, level, loudness } from './wav';

describe('wav', () => {
  it('writes 16 kHz mono 16-bit PCM with a correct header', async () => {
    const blob = encodeWav(new Float32Array([0, 0.5, -0.5, 2, -2]));
    const view = new DataView(await blob.arrayBuffer());
    const text = (offset: number) => String.fromCharCode(...new Uint8Array(view.buffer, offset, 4));

    expect(blob.type).toBe('audio/wav');
    expect([text(0), text(8), text(12), text(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data']);
    expect(view.getUint16(22, true)).toBe(1); // mono
    expect(view.getUint32(24, true)).toBe(16000);
    expect(view.getUint16(34, true)).toBe(16);
    expect(view.getUint32(40, true)).toBe(10);
    const samples = [0, 1, 2, 3, 4].map((i) => view.getInt16(44 + i * 2, true));
    // Out of range is clipped, not wrapped around.
    expect(samples).toEqual([0, 16383, -16384, 32767, -32768]);
  });

  it('joins two parts of a turn with a short pause between them', () => {
    const joined = joinAudio(new Float32Array(100).fill(0.1), new Float32Array(50).fill(0.2));
    expect(joined.length).toBe(100 + 4800 + 50);
    expect(joined[0]).toBeCloseTo(0.1);
    expect(joined[100 + 10]).toBe(0);
    expect(joined[joined.length - 1]).toBeCloseTo(0.2);
  });

  it('measures loudness per 100 ms, scaled to 0 to 1', () => {
    const levels = loudness(new Float32Array(3200).fill(0.1));
    expect(levels).toHaveLength(2);
    expect(levels[0]).toBeCloseTo(0.4);
    expect(level(new Float32Array(10).fill(1))).toBe(1);
    expect(level(new Float32Array(0))).toBe(0);
  });
});
