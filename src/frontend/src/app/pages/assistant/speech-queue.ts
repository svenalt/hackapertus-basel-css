import { SpeechApi } from './speech-api';

/** One sentence ready to play: its audio as an object URL, or none when TTS failed. */
export interface QueuedSpeech {
  text: string;
  url?: string;
}

/** Characters per second of speech, until the queue has measured the voice. */
const DEFAULT_CHARS_PER_SECOND = 17;
/**
 * How far one piece may differ from the measured pace (measured: 15 to 19 characters per
 * second for the same voice): a piece not made yet is guessed this much longer to make.
 * Its playback is not guessed shorter as well: a piece that plays shorter was also made
 * faster. Checked against measured answers: no gap, and the start about 1.5 s earlier
 * than with both guesses on the safe side.
 */
const PACE_SPREAD = 1.1;
/** Before any sentence has been measured: seconds of work per second of speech. */
/** A voice at least this fast (seconds of work per second of speech) needs no further wait. */
const FAST_FACTOR = 0.8;
const FACTOR_RESERVE = 1.05;
const MARGIN_SECONDS = 0.3;
const RECHECK_MS = 100;
/**
 * Between two TTS requests of the queue. A voice on this machine makes one text after
 * another in the order the requests arrive; requests sent at the same moment may arrive
 * the other way round, and the piece needed first would wait for a later one.
 */
export const QUEUE_SETTINGS = { sendGapMs: 50 };

/** Pieces of speech: a sentence longer than this is cut after commas … */
const LONG_SENTENCE = 80;
/** … into pieces of at least this many characters; a shorter last one stays with the one before. */
const MIN_PIECE = 30;
const SHORT_TAIL = 20;

/**
 * The pieces a sentence is read in: a long one is cut after commas. A short piece is
 * ready sooner, so the call starts sooner, and a slow voice leaves no long gap. The TTS
 * service cuts an answer the same way (`_clauses` in src/tts/api.py, after splitting it
 * into sentences, where the greeting that goes with the first one is a sentence of its
 * own): a piece read in the call is then found in its cache when the whole answer is
 * read again.
 */
export function speechPieces(sentence: string): string[] {
  if (sentence.length <= LONG_SENTENCE) return [sentence];
  const pieces: string[] = [];
  let current = '';
  for (const clause of sentence.split(/(?<=,)\s+/)) {
    current = current ? `${current} ${clause}` : clause;
    if (current.length >= MIN_PIECE) {
      pieces.push(current);
      current = '';
    }
  }
  if (current) {
    if (pieces.length && current.length < SHORT_TAIL) pieces[pieces.length - 1] += ` ${current}`;
    else pieces.push(current);
  }
  return pieces;
}

interface Item {
  text: string;
  audio: Promise<string | undefined>;
  /** When it was asked for and when its audio came, in seconds (Date.now() / 1000). */
  askedAt: number;
  doneAt?: number;
  /** Length of its audio, when the WAV could be read. */
  seconds?: number;
  failed?: boolean;
  /** Cancels its TTS request, when the sentence is dropped. */
  cancel: AbortController;
}

/**
 * The sentences of one answer, read aloud in order. Each sentence goes to TTS the moment
 * it arrives; take() hands them out in their order.
 *
 * ready() holds the start until the answer is complete: the backend may still replace
 * it (clear()), and what was said cannot be taken back. A voice slower than speech (the
 * Swiss German one on this machine makes one sentence after another) would also leave a
 * pause between sentences, so ready() waits further until every sentence still being made
 * is expected to be ready before its turn: a longer pause at the start instead of pauses
 * in the middle. The pace is measured on the sentences already made.
 */
export class SpeechQueue {
  private readonly items: Item[] = [];
  private readonly urls = new Set<string>();
  private next = 0;
  private closed = false;
  private disposed = false;
  private readonly waiting = new Set<() => void>();
  /** When the next TTS request may be sent (Date.now()). */
  private nextSend = 0;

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
    for (const piece of speechPieces(text)) this.addPiece(piece, language);
  }

  private addPiece(text: string, language: string | undefined): void {
    const wait = Math.max(0, this.nextSend - Date.now());
    this.nextSend = Date.now() + wait + QUEUE_SETTINGS.sendGapMs;
    const item = { text, askedAt: now() + wait / 1000, cancel: new AbortController() } as Item;
    const signal = AbortSignal.any([this.signal, item.cancel.signal]);
    const request = () => this.speech.speak(text, language, signal);
    item.audio = (wait ? delay(wait, signal).then(request) : request()).then(
      async (blob) => {
        item.doneAt = now();
        item.seconds = await wavSeconds(blob);
        const url = URL.createObjectURL(blob);
        if (this.disposed) {
          URL.revokeObjectURL(url);
          return undefined;
        }
        this.urls.add(url);
        this.notify();
        return url;
      },
      () => {
        item.failed = true;
        this.notify();
        return undefined;
      },
    );
    this.items.push(item);
    this.notify();
  }

  /**
   * Drops the sentences not yet handed out: the answer was replaced. Their audio, still
   * being made, is freed when it comes; the TTS requests are cancelled.
   */
  clear(): void {
    for (const item of this.items.splice(this.next)) {
      item.cancel.abort();
      void item.audio.then((url) => url && this.done(url));
    }
    this.notify();
  }

  /** No more sentences: take() resolves null once the last one is handed out. */
  close(): void {
    this.closed = true;
    this.notify();
  }

  /**
   * Resolves once the answer is complete and can be read without a pause between its
   * sentences (see the class comment), or there is nothing more to wait for.
   */
  async ready(): Promise<void> {
    while (!this.canPlayThrough()) {
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, RECHECK_MS); // the estimate improves with time too
        this.waiting.add(() => {
          clearTimeout(timer);
          resolve();
        });
      });
    }
  }

  /** The next sentence in order, once its audio is ready; null when the answer is done. */
  async take(): Promise<QueuedSpeech | null> {
    while (this.next >= this.items.length) {
      if (this.closed || this.disposed) return null;
      await new Promise<void>((resolve) => this.waiting.add(resolve));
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

  private canPlayThrough(): boolean {
    if (this.disposed) return true;
    const rest = this.items.slice(this.next).filter((item) => !item.failed);
    if (this.closed && rest.every((item) => item.doneAt !== undefined)) return true;
    if (!this.closed || rest[0].doneAt === undefined) return false;
    const measured = this.factor();
    // Unmeasured (audio that is no WAV) or fast: no pause to fear.
    if (measured === undefined || measured <= FAST_FACTOR) return true;
    const factor = measured * FACTOR_RESERVE;
    const perSecond = this.charsPerSecond();
    const time = now();
    // Seconds from now: when each sentence would start playing, and when the one before
    // it will be made (the service makes one after another, in order).
    let playsAt = 0;
    let madeAt = Math.max(...this.items.map((item) => (item.doneAt ?? -Infinity) - time), -Infinity);
    for (const item of rest) {
      if (item.doneAt === undefined) {
        const start = Math.max(madeAt, item.askedAt - time);
        const seconds = item.text.length / perSecond;
        madeAt = Math.max(0, start + factor * seconds * PACE_SPREAD);
        if (madeAt > playsAt - MARGIN_SECONDS) return false;
        playsAt += seconds;
      } else {
        playsAt += item.seconds ?? item.text.length / perSecond / PACE_SPREAD;
      }
    }
    return true;
  }

  /** The pace of the voice: characters per second of the audio made so far. */
  private charsPerSecond(): number {
    const measured = this.items.filter((item) => item.seconds);
    const seconds = measured.reduce((sum, item) => sum + item.seconds!, 0);
    const chars = measured.reduce((sum, item) => sum + item.text.length, 0);
    return seconds > 0 ? chars / seconds : DEFAULT_CHARS_PER_SECOND;
  }

  /** Seconds of work per second of speech, the slowest measured; undefined before any. */
  private factor(): number | undefined {
    let slowest = 0;
    let before: number | undefined;
    for (const item of this.items) {
      if (item.doneAt === undefined) break;
      const made = item.doneAt - Math.max(item.askedAt, before ?? -Infinity);
      if (item.seconds) slowest = Math.max(slowest, made / item.seconds);
      before = item.doneAt;
    }
    return slowest || undefined;
  }

  private notify(): void {
    const waiting = [...this.waiting];
    this.waiting.clear();
    waiting.forEach((wake) => wake());
  }
}

/** Resolves after `ms`, or rejects at once when the signal aborts. */
function delay(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    const timer = setTimeout(resolve, ms);
    signal.addEventListener('abort', () => {
      clearTimeout(timer);
      reject(signal.reason);
    }, { once: true });
  });
}

function now(): number {
  return Date.now() / 1000;
}

/** Length of a 16-bit PCM WAV from its header and size; undefined for anything else. */
async function wavSeconds(blob: Blob): Promise<number | undefined> {
  try {
    const header = new DataView(await blob.slice(0, 44).arrayBuffer());
    if (header.byteLength < 44 || header.getUint32(0, false) !== 0x52494646) return undefined; // "RIFF"
    const bytesPerSecond = header.getUint32(28, true);
    return bytesPerSecond ? (blob.size - 44) / bytesPerSecond : undefined;
  } catch {
    return undefined;
  }
}
