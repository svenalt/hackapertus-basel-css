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
/**
 * How long stop() waits for the recorder to hand over the recording. When the audio
 * system fails underneath (seen in the iOS simulator) that never happens, and the
 * stop button would do nothing; after this, what was recorded so far is used.
 */
export const STOP_TIMEOUT_MS = 2000;

/** Why the microphone could not be used. */
export type MicError = 'denied' | 'nodevice' | 'busy' | 'unsupported';

/** What the browser says about microphone access, before asking. */
export type MicPermission = 'granted' | 'prompt' | 'denied' | 'unknown';

/** Maps a getUserMedia or MediaRecorder failure to what the user can do about it. */
export function micErrorOf(error: unknown): MicError {
  const name = (error as { name?: string } | null)?.name;
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'denied';
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'nodevice';
  if (name === 'NotReadableError' || name === 'AbortError') return 'busy';
  return 'unsupported';
}

/** Whether recording can work in this browser at all (HTTPS or localhost, an API). */
export function canRecord(): boolean {
  return !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';
}

/**
 * Microphone permission without triggering the browser's prompt. Browsers without
 * the Permissions API for the microphone (older Safari) answer 'unknown'.
 * onChange fires when the user changes it in the site settings.
 */
export async function micPermission(
  onChange?: (state: MicPermission) => void,
): Promise<MicPermission> {
  try {
    const status = await navigator.permissions.query({ name: 'microphone' as PermissionName });
    if (onChange) status.onchange = () => onChange(status.state);
    return status.state;
  } catch {
    return 'unknown';
  }
}

/** Problems a recording can have, found from its loudness. */
export type RecordingIssue = 'short' | 'silent' | 'noisy';

/** Shorter than this is a slip of the finger, not a question. */
export const MIN_RECORDING_MS = 800;
/** Loudness (0 to 1, see Session) that speech passes; a silent room stays below. */
const SPEECH_LEVEL = 0.08;
/** Background this loud even in the quietest moments drowns out the voice. */
const NOISE_LEVEL = 0.35;

/** Loudness the quietest fifth of the samples stays under: the background. */
function floorOf(levels: number[]): number {
  const sorted = [...levels].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length * 0.2)] ?? 0;
}

/**
 * What is wrong with a finished recording, or null. 'short' and 'silent' are not
 * worth sending; 'noisy' may still be understood, so it is only a warning.
 */
export function recordingIssue(levels: number[], durationMs: number): RecordingIssue | null {
  if (durationMs < MIN_RECORDING_MS) return 'short';
  if (!levels.length || Math.max(...levels) < SPEECH_LEVEL) return 'silent';
  if (levels.length >= 10 && floorOf(levels) > NOISE_LEVEL) return 'noisy';
  return null;
}

/**
 * While recording: a hint once the last 2.6 seconds (the live bars) were all silent,
 * or all loud. Nothing in the first moments, before the bars hold real samples.
 */
export function liveIssue(live: number[], elapsedMs: number): 'silent' | 'noisy' | null {
  if (elapsedMs < live.length * TICK_MS + 200) return null;
  if (Math.max(...live) < SPEECH_LEVEL) return 'silent';
  if (floorOf(live) > NOISE_LEVEL) return 'noisy';
  return null;
}

/** Records from the microphone and reports elapsed time and live loudness. */
@Injectable()
export class Recorder implements OnDestroy {
  /** The last 26 loudness values, 0 to 1, for the live waveform. */
  readonly live = signal<number[]>(new Array(LIVE_BARS).fill(0.08));
  readonly elapsedMs = signal(0);

  private session: Session | null = null;
  private readonly urls: string[] = [];

  /**
   * Asks for the microphone without recording: the browser shows its prompt once.
   * Resolves when access is granted, rejects with the browser's error otherwise.
   */
  async requestAccess(): Promise<void> {
    if (!canRecord()) throw new Error('Recording is not supported in this browser');
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((track) => track.stop());
  }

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
    if (!canRecord()) {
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
    const stopped = new Promise<void>((resolve) => {
      recorder.onstop = () => resolve();
      recorder.onerror = () => resolve();
      setTimeout(resolve, STOP_TIMEOUT_MS);
    });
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
