/** Mono samples between -1 and 1 as a 16-bit PCM WAV file (what the STT service decodes). */
export function encodeWav(samples: Float32Array, sampleRate = 16000): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset: number, value: string) =>
    [...value].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)));
  text(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, 'WAVE');
  text(12, 'fmt ');
  view.setUint32(16, 16, true); // size of the format chunk
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // bytes per second
  view.setUint16(32, 2, true); // bytes per sample
  view.setUint16(34, 16, true); // bits per sample
  text(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => {
    const clipped = Math.max(-1, Math.min(1, sample));
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true);
  });
  return new Blob([buffer], { type: 'audio/wav' });
}

/** Loudness of one frame, 0 to 1, scaled like the recorder's live bars. */
export function level(frame: Float32Array): number {
  let sum = 0;
  for (const sample of frame) sum += sample * sample;
  return Math.min(1, Math.sqrt(sum / Math.max(1, frame.length)) * 4);
}

/** Loudness every `everyMs`, 0 to 1, scaled like the recorder's (for the waveform bars). */
export function loudness(samples: Float32Array, sampleRate = 16000, everyMs = 100): number[] {
  const step = Math.max(1, Math.round((sampleRate * everyMs) / 1000));
  const levels: number[] = [];
  for (let start = 0; start < samples.length; start += step) {
    levels.push(level(samples.subarray(start, start + step)));
  }
  return levels;
}

/** Two recordings of the same turn joined, with a short pause between them. */
export function joinAudio(
  first: Float32Array,
  second: Float32Array,
  sampleRate = 16000,
): Float32Array {
  const pause = Math.round(sampleRate * 0.3);
  const joined = new Float32Array(first.length + pause + second.length);
  joined.set(first, 0);
  joined.set(second, first.length + pause);
  return joined;
}
