import { InjectionToken } from '@angular/core';
import { EnergyVad } from './energy-vad';
import { level } from './wav';

/** What the voice activity detector reports. Audio is mono, 16 kHz, between -1 and 1. */
export interface VadCallbacks {
  onSpeechStart(): void;
  /** The speech has lasted minSpeechMs: no cough or click. Always before onSpeechEnd. */
  onSpeechConfirmed(): void;
  onSpeechEnd(audio: Float32Array): void;
  /** Speech started but was too short to count (a cough, a click). */
  onMisfire(): void;
  /** Loudness 0 to 1, about every 30 ms, for the live display. */
  onLevel(level: number): void;
}

/**
 * Listens to the microphone and says when someone starts and stops speaking. While the
 * bot speaks, 'botSpeaking' raises the threshold, so its own voice coming back through
 * the microphone does not count as an interruption.
 */
export interface VoiceActivityDetector {
  start(): Promise<void>;
  setMode(mode: 'listening' | 'botSpeaking'): void;
  /** Ends the current turn now, as if the speaker had paused (the "Fertig" button). */
  endTurn(): void;
  destroy(): void;
}

export type VadFactory = (callbacks: VadCallbacks) => VoiceActivityDetector;

/**
 * Turn detection. 700 ms of silence ends a turn: long enough for the short pauses of
 * someone thinking, short enough to feel like a conversation.
 */
export const VAD_SETTINGS = {
  /** Silero's speech probability, 0 to 1. */
  listening: { positiveSpeechThreshold: 0.5, negativeSpeechThreshold: 0.35 },
  botSpeaking: { positiveSpeechThreshold: 0.9, negativeSpeechThreshold: 0.6 },
  redemptionMs: 700,
  preSpeechPadMs: 300,
  minSpeechMs: 250,
};

/** Where angular.json copies the Silero model, the worklet and the ONNX runtime. */
const ASSETS = '/vad/';

/**
 * Silero VAD (MIT), run in the browser with ONNX Runtime Web: the audio never leaves the
 * device for turn detection. The library (several MB with the runtime) is loaded only
 * when a call starts.
 */
export class SileroVad implements VoiceActivityDetector {
  private vad?: import('@ricky0123/vad-web').MicVAD;
  private destroyed = false;

  constructor(private readonly callbacks: VadCallbacks) {}

  async start(): Promise<void> {
    const { MicVAD } = await import('@ricky0123/vad-web');
    const vad = await MicVAD.new({
      model: 'v5',
      baseAssetPath: ASSETS,
      onnxWASMBasePath: ASSETS,
      ortConfig: (ort) => {
        ort.env.logLevel = 'error';
        // Without cross-origin isolation there are no threads in WebAssembly anyway.
        ort.env.wasm.numThreads = 1;
      },
      ...VAD_SETTINGS.listening,
      redemptionMs: VAD_SETTINGS.redemptionMs,
      preSpeechPadMs: VAD_SETTINGS.preSpeechPadMs,
      minSpeechMs: VAD_SETTINGS.minSpeechMs,
      submitUserSpeechOnPause: true,
      getStream: () =>
        navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        }),
      onSpeechStart: () => this.callbacks.onSpeechStart(),
      onSpeechRealStart: () => this.callbacks.onSpeechConfirmed(),
      onSpeechEnd: (audio) => this.callbacks.onSpeechEnd(audio),
      onVADMisfire: () => this.callbacks.onMisfire(),
      onFrameProcessed: (_probabilities, frame) => this.callbacks.onLevel(level(frame)),
    });
    if (this.destroyed) {
      void vad.destroy();
      return;
    }
    this.vad = vad;
    await vad.start();
  }

  setMode(mode: 'listening' | 'botSpeaking'): void {
    this.vad?.setOptions(VAD_SETTINGS[mode]);
  }

  endTurn(): void {
    const vad = this.vad;
    if (!vad) return;
    // Pausing hands over the speech so far (submitUserSpeechOnPause); then listen on.
    void vad.pause().then(() => (this.destroyed ? undefined : vad.start()));
  }

  destroy(): void {
    this.destroyed = true;
    void this.vad?.destroy();
    this.vad = undefined;
  }
}

/**
 * Silero first; if its files cannot load (an old browser, a server without the WASM
 * type), the simple loudness detector of energy-vad.ts takes over. No microphone
 * permission is not something a fallback can fix: that error goes to the caller.
 */
export class FallbackVad implements VoiceActivityDetector {
  private active: VoiceActivityDetector;

  constructor(
    private readonly callbacks: VadCallbacks,
    private readonly fallback: (callbacks: VadCallbacks) => VoiceActivityDetector,
    primary: (callbacks: VadCallbacks) => VoiceActivityDetector = (c) => new SileroVad(c),
  ) {
    this.active = primary(callbacks);
  }

  async start(): Promise<void> {
    try {
      await this.active.start();
    } catch (error) {
      if (isPermissionError(error)) throw error;
      console.warn('Silero VAD did not start, using the loudness detector instead', error);
      this.active.destroy();
      this.active = this.fallback(this.callbacks);
      await this.active.start();
    }
  }

  setMode(mode: 'listening' | 'botSpeaking'): void {
    this.active.setMode(mode);
  }

  endTurn(): void {
    this.active.endTurn();
  }

  destroy(): void {
    this.active.destroy();
  }
}

export function isPermissionError(error: unknown): boolean {
  const name = (error as { name?: string } | null)?.name;
  return name === 'NotAllowedError' || name === 'NotFoundError' || name === 'SecurityError';
}

export const VAD_FACTORY = new InjectionToken<VadFactory>('VAD_FACTORY', {
  factory: () => (callbacks) => new FallbackVad(callbacks, (c) => new EnergyVad(c)),
});
