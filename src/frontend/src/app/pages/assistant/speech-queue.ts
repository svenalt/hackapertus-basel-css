import { SpeechApi } from './speech-api';

/** One sentence ready to play: its audio as an object URL, or none when TTS failed. */
export interface QueuedSpeech {
  text: string;
  url?: string;
}

/**
 * The sentences of one answer, read aloud in order while the answer is still being
 * written. Each sentence goes to TTS the moment it arrives, so the next one is usually
 * ready before the current one ends; take() hands them out in their order.
 */
export class SpeechQueue {
  private readonly items: { text: string; audio: Promise<string | undefined> }[] = [];
  private readonly urls = new Set<string>();
  private next = 0;
  private closed = false;
  private disposed = false;
  private wake?: () => void;

  constructor(
    private readonly speech: SpeechApi,
    private readonly signal: AbortSignal,
    private readonly language?: string,
  ) {}

  /** Sentences added so far. */
  get size(): number {
    return this.items.length;
  }

  /** A sentence to read, in `language` (else the queue's, else the interface language). */
  add(text: string, language = this.language): void {
    if (this.closed || this.disposed) return;
    const audio = this.speech.speak(text, language, this.signal).then(
      (blob) => {
        const url = URL.createObjectURL(blob);
        if (this.disposed) {
          URL.revokeObjectURL(url);
          return undefined;
        }
        this.urls.add(url);
        return url;
      },
      () => undefined,
    );
    this.items.push({ text, audio });
    this.notify();
  }

  /** No more sentences: take() resolves null once the last one is handed out. */
  close(): void {
    this.closed = true;
    this.notify();
  }

  /** The next sentence in order, once its audio is ready; null when the answer is done. */
  async take(): Promise<QueuedSpeech | null> {
    while (this.next >= this.items.length) {
      if (this.closed || this.disposed) return null;
      await new Promise<void>((resolve) => (this.wake = resolve));
    }
    const item = this.items[this.next++];
    const url = await item.audio;
    return this.disposed ? null : { text: item.text, url };
  }

  /** A sentence was played: its audio is no longer needed. */
  done(url: string): void {
    if (this.urls.delete(url)) URL.revokeObjectURL(url);
  }

  /** Drops everything not yet played (interrupted or hung up). */
  dispose(): void {
    this.disposed = true;
    this.urls.forEach((url) => URL.revokeObjectURL(url));
    this.urls.clear();
    this.notify();
  }

  private notify(): void {
    const wake = this.wake;
    this.wake = undefined;
    wake?.();
  }
}
