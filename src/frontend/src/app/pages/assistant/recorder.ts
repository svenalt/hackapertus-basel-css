import { Injectable, OnDestroy, signal } from '@angular/core';

/** A finished voice recording. */
export interface Recording {
  blob: Blob;
  /** Object URL for playback; revoked when the assistant page closes. */
  url: string;
  durationMs: number;
  /** Loudness every 100 ms, 0 to 1: the source of the waveforms. */
  levels: number[];
}

const LIVE_BARS = 26;
const TICK_MS = 100;

/** Records from the microphone and reports elapsed time and live loudness. */
@Injectable()
export class Recorder implements OnDestroy {
  /** The last 26 loudness values, 0 to 1, for the live waveform. */
  readonly live = signal<number[]>(new Array(LIVE_BARS).fill(0.08));
  readonly elapsedMs = signal(0);

  private session: Session | null = null;
  private readonly urls: string[] = [];

  /** Starts recording. Rejects if there is no microphone or no permission. */
  start(): Promise<void> {
    this.discard();
    this.elapsedMs.set(0);
    this.live.set(new Array(LIVE_BARS).fill(0.08));
    const session = new Session((level, elapsed) => {
      this.elapsedMs.set(elapsed);
      this.live.update((bars) => [...bars.slice(1), level]);
    });
    this.session = session;
    return session.ready.catch((error) => {
      if (this.session === session) this.session = null;
      throw error;
    });
  }

  /** Stops and returns the recording, or null if it never started. */
  async stop(): Promise<Recording | null> {
    const session = this.session;
    this.session = null;
    if (!session) return null;
    const recording = await session.stop();
    if (recording) this.urls.push(recording.url);
    return recording;
  }

  /** Stops and throws the recording away. */
  discard(): void {
    this.session?.cancel();
    this.session = null;
  }

  ngOnDestroy(): void {
    this.discard();
    this.urls.forEach((url) => URL.revokeObjectURL(url));
  }
}

class Session {
  readonly ready: Promise<void>;
  private stream?: MediaStream;
  private recorder?: MediaRecorder;
  private audioContext?: AudioContext;
  private timer?: ReturnType<typeof setInterval>;
  private readonly chunks: Blob[] = [];
  private readonly levels: number[] = [];
  private startedAt = 0;
  private cancelled = false;

  constructor(private readonly onTick: (level: number, elapsedMs: number) => void) {
    this.ready = this.open();
  }

  private async open(): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      throw new Error('Recording is not supported in this browser');
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (this.cancelled) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    this.stream = stream;
    this.recorder = new MediaRecorder(stream);
    this.recorder.ondataavailable = (event) => {
      if (event.data.size) this.chunks.push(event.data);
    };
    this.recorder.start();

    this.audioContext = new AudioContext();
    const analyser = this.audioContext.createAnalyser();
    analyser.fftSize = 1024;
    this.audioContext.createMediaStreamSource(stream).connect(analyser);
    const samples = new Uint8Array(analyser.fftSize);

    this.startedAt = performance.now();
    this.timer = setInterval(() => {
      analyser.getByteTimeDomainData(samples);
      let sum = 0;
      for (const sample of samples) sum += ((sample - 128) / 128) ** 2;
      // RMS of speech rarely passes 0.3; stretch it to fill the bar height.
      const level = Math.min(1, Math.sqrt(sum / samples.length) * 4);
      this.levels.push(level);
      this.onTick(level, performance.now() - this.startedAt);
    }, TICK_MS);
  }

  async stop(): Promise<Recording | null> {
    try {
      await this.ready;
    } catch {
      return null;
    }
    const recorder = this.recorder;
    if (!recorder || this.cancelled) return null;
    const durationMs = performance.now() - this.startedAt;
    const stopped = new Promise<void>((resolve) => (recorder.onstop = () => resolve()));
    recorder.stop();
    this.release();
    await stopped;
    const blob = new Blob(this.chunks, { type: recorder.mimeType || 'audio/webm' });
    return { blob, url: URL.createObjectURL(blob), durationMs, levels: this.levels };
  }

  cancel(): void {
    this.cancelled = true;
    if (this.recorder?.state === 'recording') this.recorder.stop();
    this.release();
  }

  private release(): void {
    clearInterval(this.timer);
    this.stream?.getTracks().forEach((track) => track.stop());
    void this.audioContext?.close().catch(() => undefined);
    this.audioContext = undefined;
  }
}

/** Reduces loudness values to `count` bar heights between `min` and `max` pixels. */
export function toBars(levels: number[], count: number, min: number, max: number): number[] {
  if (!levels.length) return new Array(count).fill(min);
  const peak = Math.max(...levels, 0.05);
  return Array.from({ length: count }, (_, i) => {
    const from = Math.floor((i * levels.length) / count);
    const to = Math.max(from + 1, Math.floor(((i + 1) * levels.length) / count));
    const slice = levels.slice(from, to);
    const value = slice.length ? Math.max(...slice) : levels[levels.length - 1];
    return Math.round(min + (max - min) * (value / peak));
  });
}

/** m:ss */
export function formatDuration(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
