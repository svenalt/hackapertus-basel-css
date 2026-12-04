import type { VadCallbacks, VoiceActivityDetector } from './vad';
import { level } from './wav';

export type EndpointEvent =
  | { type: 'start' }
  | { type: 'confirmed' }
  | { type: 'end'; audio: Float32Array }
  | { type: 'misfire' };

/** Same timing as Silero (VAD_SETTINGS); loudness instead of a speech probability. */
export const ENERGY_SETTINGS = {
  redemptionMs: 700,
  preSpeechPadMs: 300,
  minSpeechMs: 250,
  /** Loudness (0 to 1) that counts as speech at least; louder while the bot speaks. */
  minLevel: { listening: 0.06, botSpeaking: 0.18 },
  /** Speech is this many times louder than the background noise. */
  overNoise: 3,
};

/**
 * Turn detection from loudness alone, frame by frame: no browser APIs, so it is tested
 * directly. Quiet frames teach it the background noise; speech is clearly louder.
 */
export class Endpointer {
  mode: 'listening' | 'botSpeaking' = 'listening';
  private noise = 0.01;
  private speaking = false;
  private confirmed = false;
  private speechMs = 0;
  private silenceMs = 0;
  private pre: Float32Array[] = [];
  private chunks: Float32Array[] = [];

  constructor(private readonly settings = ENERGY_SETTINGS) {}

  feed(frame: Float32Array, frameMs: number): EndpointEvent[] {
    const loud = level(frame);
    const isSpeech =
      loud > Math.max(this.settings.minLevel[this.mode], this.noise * this.settings.overNoise);
    const events: EndpointEvent[] = [];

    if (!this.speaking) {
      if (!isSpeech) {
        // Learnt only while listening: the bot's own voice is not background noise.
        if (this.mode === 'listening') this.noise = this.noise * 0.95 + loud * 0.05;
        this.pre.push(frame);
        if (this.pre.length * frameMs > this.settings.preSpeechPadMs) this.pre.shift();
        return events;
      }
      this.speaking = true;
      this.confirmed = false;
      this.speechMs = 0;
      this.silenceMs = 0;
      this.chunks = [...this.pre];
      this.pre = [];
      events.push({ type: 'start' });
    }

    this.chunks.push(frame);
    if (isSpeech) {
      this.speechMs += frameMs;
      this.silenceMs = 0;
      if (!this.confirmed && this.speechMs >= this.settings.minSpeechMs) {
        this.confirmed = true;
        events.push({ type: 'confirmed' });
      }
    } else {
      this.silenceMs += frameMs;
      if (this.silenceMs >= this.settings.redemptionMs) events.push(this.finish());
    }
    return events;
  }

  /** Ends the current speech now (the "Fertig" button); nothing when there is none. */
  flush(): EndpointEvent[] {
    if (!this.speaking) return [];
    // Pressed right away: what was said counts, even if shorter than minSpeechMs.
    const events: EndpointEvent[] = this.confirmed ? [] : [{ type: 'confirmed' }];
    this.confirmed = true;
    return [...events, this.finish()];
  }

  private finish(): EndpointEvent {
    this.speaking = false;
    const event: EndpointEvent = this.confirmed
      ? { type: 'end', audio: concat(this.chunks) }
      : { type: 'misfire' };
    this.chunks = [];
    return event;
  }
}

function concat(chunks: Float32Array[]): Float32Array {
  const joined = new Float32Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0));
  let offset = 0;
  for (const chunk of chunks) {
    joined.set(chunk, offset);
    offset += chunk.length;
  }
  return joined;
}

const RATE = 16000;
const FRAME = 512; // 32 ms at 16 kHz, like Silero

/**
 * Fallback when Silero cannot load: the microphone in 32 ms frames at 16 kHz through
 * the Endpointer. Fine with headphones and a quiet room, weaker with background noise.
 */
export class EnergyVad implements VoiceActivityDetector {
  private readonly endpointer = new Endpointer();
  private stream?: MediaStream;
  private context?: AudioContext;
  private pending = new Float32Array(0);
  private destroyed = false;

  constructor(private readonly callbacks: VadCallbacks) {}

  async start(): Promise<void> {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    if (this.destroyed) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    this.stream = stream;
    const context = (this.context = new AudioContext());
    const source = context.createMediaStreamSource(stream);
    // ScriptProcessor is old but everywhere, and enough for 32 ms frames.
    const processor = context.createScriptProcessor(2048, 1, 1);
    const mute = context.createGain();
    mute.gain.value = 0;
    processor.onaudioprocess = (event) =>
      this.take(downsample(event.inputBuffer.getChannelData(0), context.sampleRate));
    source.connect(processor);
    processor.connect(mute);
    mute.connect(context.destination);
    await context.resume();
  }

  setMode(mode: 'listening' | 'botSpeaking'): void {
    this.endpointer.mode = mode;
  }

  endTurn(): void {
    this.emit(this.endpointer.flush());
  }

  destroy(): void {
    this.destroyed = true;
    this.stream?.getTracks().forEach((track) => track.stop());
    void this.context?.close().catch(() => undefined);
  }

  private take(samples: Float32Array): void {
    const all = new Float32Array(this.pending.length + samples.length);
    all.set(this.pending);
    all.set(samples, this.pending.length);
    let start = 0;
    for (; start + FRAME <= all.length; start += FRAME) {
      const frame = all.slice(start, start + FRAME);
      this.callbacks.onLevel(level(frame));
      this.emit(this.endpointer.feed(frame, (FRAME / RATE) * 1000));
    }
    this.pending = all.slice(start);
  }

  private emit(events: EndpointEvent[]): void {
    for (const event of events) {
      if (event.type === 'start') this.callbacks.onSpeechStart();
      else if (event.type === 'confirmed') this.callbacks.onSpeechConfirmed();
      else if (event.type === 'end') this.callbacks.onSpeechEnd(event.audio);
      else this.callbacks.onMisfire();
    }
  }
}

/** To 16 kHz by averaging; the microphone usually runs at 44.1 or 48 kHz. */
export function downsample(samples: Float32Array, rate: number): Float32Array {
  if (rate === RATE) return samples;
  const ratio = rate / RATE;
  const out = new Float32Array(Math.floor(samples.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const from = Math.floor(i * ratio);
    const to = Math.min(samples.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = from; j < to; j++) sum += samples[j];
    out[i] = sum / Math.max(1, to - from);
  }
  return out;
}
