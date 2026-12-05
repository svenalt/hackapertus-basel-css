import { inject, Injectable, OnDestroy, signal } from '@angular/core';
import { I18n, MessageKey } from '../../i18n/i18n';
import { AudioPlayer, PlayResult } from './player';
import { SpeechApi } from './speech-api';
import { SpeechQueue } from './speech-queue';
import { isPermissionError, VAD_FACTORY, VoiceActivityDetector } from './vad';
import { joinAudio } from './wav';

/**
 * A call: off → starting → listening → userSpeaking → thinking → botSpeaking →
 * listening … until hung up.
 */
export type CallState =
  'off' | 'starting' | 'listening' | 'userSpeaking' | 'thinking' | 'botSpeaking';

/** What the page does for the call: the chat bubbles and the backend live there. */
export interface CallHost {
  /**
   * Shows the turn and asks the backend, reporting each sentence of the answer through
   * `sentence` as soon as it is written, so its audio is made while the answer is still
   * being written. `retract` drops the sentences reported so far, when the backend
   * replaced the answer: the valid sentences follow.
   * Resolves with the whole answer, or null when `signal` aborted it: then the turn is
   * taken back out of the chat, because the caller kept speaking and the next turn
   * contains it.
   */
  answer(
    audio: Float32Array,
    signal: AbortSignal,
    sentence: (text: string, language?: string) => void,
    retract: () => void,
  ): Promise<{ id: number; text: string } | null>;
  /** A short notice for the caller (no microphone, call could not start). */
  notice(message: string): void;
}

export const CALL_SETTINGS = {
  /** No answer this long after the caller stopped: a short filler phrase. */
  fillerAfterMs: 700,
  /** Still waiting: a second one. */
  secondFillerAfterMs: 8000,
  /** A turn longer than this ends by itself. */
  maxTurnMs: 30_000,
  /** The caller starts speaking over the bot: this quiet until the speech is confirmed. */
  duckVolume: 0.25,
  /** Speech in the first moment of playback is the bot's own voice coming back. */
  echoGuardMs: 300,
};

/** Short phrases while the answer is still being written, in the interface language. */
export const FILLERS: MessageKey[] = ['call.filler1', 'call.filler2', 'call.filler3'];
/** Played when the answer cannot be read aloud: the text is in the chat anyway. */
export const CANNOT_SPEAK: MessageKey = 'call.cannotSpeak';

const LEVEL_BARS = 24;

/**
 * Hands-free conversation. The detector (vad.ts) hears when the caller starts and stops;
 * each turn goes to the host, the answer is read aloud sentence by sentence while it is
 * still being written (SpeechQueue), then the microphone listens again. Speaking over the
 * bot interrupts it (soft barge-in): first quieter, stopped once the speech is confirmed.
 * Every turn carries a number and an AbortController, so an answer that arrives after an
 * interruption is dropped. Once the first sentence has come, the turn is answered: an
 * interruption then only stops the voice, and the answer still completes in the chat.
 */
@Injectable()
export class Conversation implements OnDestroy {
  private readonly vadFactory = inject(VAD_FACTORY);
  private readonly speech = inject(SpeechApi);
  private readonly player = inject(AudioPlayer);
  private readonly t = inject(I18n).t;

  readonly state = signal<CallState>('off');
  /**
   * The caller muted the microphone: nothing it hears counts, so talk in the background
   * is not taken for a question. A question already asked is still answered and read.
   */
  readonly muted = signal(false);
  /** Recent microphone loudness, 0 to 1, for the live bars. */
  readonly levels = signal<number[]>(new Array(LEVEL_BARS).fill(0));

  private host?: CallHost;
  private vad?: VoiceActivityDetector;
  private turn = 0;
  private controller?: AbortController;
  /** TTS and playback of the current turn's sentences. */
  private queue?: SpeechQueue;
  private voice?: AbortController;
  /** The first sentence of the current turn has come: the request is no longer dropped. */
  private committed = false;
  /** Audio of the turn whose answer is still pending: joined if the caller goes on. */
  private pending?: Float32Array;
  /** Filler phrases as object URLs by their text, fetched once per page and language. */
  private readonly fillers = new Map<string, string>();
  private fillerCount = 0;
  private fillerTimers: ReturnType<typeof setTimeout>[] = [];
  private filler?: Promise<PlayResult>;
  private turnTimer?: ReturnType<typeof setTimeout>;
  private playStartedAt = 0;
  /** The current speech started during the echo guard: it is not the caller. */
  private ignoring = false;
  private ducked = false;
  private talking = false;
  /** The current speech started while muted: it is dropped, whatever comes of it. */
  private unheard = false;

  get active(): boolean {
    return this.state() !== 'off';
  }

  /**
   * Starts the call. Call it straight from the tap: playing audio later is only allowed
   * because this unlocks it now. Resolves false when there is no microphone.
   */
  async start(host: CallHost): Promise<boolean> {
    if (this.active) return true;
    this.player.unlock();
    this.host = host;
    this.state.set('starting');
    const vad = this.vadFactory({
      onSpeechStart: () => this.speechStarted(),
      onSpeechConfirmed: () => this.speechConfirmed(),
      onSpeechEnd: (audio) => this.speechEnded(audio),
      onMisfire: () => this.misfire(),
      onLevel: (level) => {
        if (!this.muted()) this.levels.update((bars) => [...bars.slice(1), level]);
      },
    });
    this.vad = vad;
    try {
      await vad.start();
    } catch (error) {
      if (this.vad !== vad) return false;
      this.stop();
      host.notice(isPermissionError(error) ? this.t('call.noMic') : this.t('call.failed'));
      return false;
    }
    if (this.vad !== vad) return false; // hung up while the microphone was starting
    this.state.set('listening');
    void this.loadFillers();
    return true;
  }

  /** Hangs up: stops listening, speaking and every pending request. */
  stop(): void {
    this.controller?.abort();
    this.interrupt();
    this.pending = undefined;
    this.vad?.destroy();
    this.vad = undefined;
    this.ignoring = this.ducked = this.talking = this.unheard = false;
    this.muted.set(false);
    this.state.set('off');
    this.levels.set(new Array(LEVEL_BARS).fill(0));
  }

  /** "Fertig": the caller is done, no need to wait for the pause. */
  endTurn(): void {
    if (this.state() === 'userSpeaking') this.vad?.endTurn();
  }

  /**
   * Mutes or unmutes the microphone. Muted in the middle of a question, what was said
   * until then goes out as after a pause; nothing after it is used. Unmuted while the
   * detector still follows speech that began muted, that speech is ended and dropped,
   * so the caller is heard from the tap on.
   */
  setMuted(muted: boolean): void {
    if (!this.active || muted === this.muted()) return;
    this.muted.set(muted);
    if (muted) {
      this.levels.set(new Array(LEVEL_BARS).fill(0));
      if (this.ducked) {
        this.player.setVolume(1); // speech over the bot that was not confirmed yet
        this.ducked = false;
      }
      if (this.talking && !this.ignoring) this.vad?.endTurn();
    } else if (this.unheard) {
      this.vad?.endTurn();
    }
  }

  toggleMute(): void {
    this.setMuted(!this.muted());
  }

  ngOnDestroy(): void {
    this.stop();
    this.fillers.forEach((url) => URL.revokeObjectURL(url));
    this.fillers.clear();
  }

  // --- What the detector hears ------------------------------------------------

  private speechStarted(): void {
    if (!this.listeningAtAll()) return;
    if (this.muted()) {
      this.unheard = true;
      return;
    }
    if (this.player.playing) {
      if (Date.now() - this.playStartedAt < CALL_SETTINGS.echoGuardMs) {
        this.ignoring = true;
        return;
      }
      this.player.setVolume(CALL_SETTINGS.duckVolume);
      this.ducked = true;
    }
    this.talking = true;
    if (this.state() === 'listening') this.state.set('userSpeaking');
  }

  private speechConfirmed(): void {
    if (!this.listeningAtAll() || this.ignoring || this.unheard) return;
    this.talking = true;
    this.ducked = false;
    // Over the bot or while waiting for the answer: the caller has more to say.
    if (this.state() !== 'userSpeaking') this.interrupt();
    this.state.set('userSpeaking');
    this.vad?.setMode('listening');
    clearTimeout(this.turnTimer);
    this.turnTimer = setTimeout(() => this.vad?.endTurn(), CALL_SETTINGS.maxTurnMs);
  }

  private speechEnded(audio: Float32Array): void {
    clearTimeout(this.turnTimer);
    if (this.ignoring || this.unheard) {
      this.ignoring = this.unheard = false;
      return;
    }
    if (!this.listeningAtAll()) return;
    if (this.state() !== 'userSpeaking') this.speechConfirmed();
    this.talking = false;
    const turn = this.pending ? joinAudio(this.pending, audio) : audio;
    void this.runTurn(turn);
  }

  private misfire(): void {
    if (this.ignoring || this.unheard) {
      this.ignoring = this.unheard = false;
      return;
    }
    this.talking = false;
    if (this.ducked) {
      this.player.setVolume(1);
      this.ducked = false;
    }
    if (this.state() === 'userSpeaking') this.state.set('listening');
  }

  private listeningAtAll(): boolean {
    return this.state() !== 'off' && this.state() !== 'starting';
  }

  // --- One turn ----------------------------------------------------------------

  private async runTurn(audio: Float32Array): Promise<void> {
    const turn = ++this.turn;
    const controller = (this.controller = new AbortController());
    const voice = (this.voice = new AbortController());
    const queue = (this.queue = new SpeechQueue(this.speech, voice.signal));
    this.pending = audio;
    this.committed = false;
    this.state.set('thinking');
    this.scheduleFillers(turn);
    const speaking = this.speak(turn, queue);

    let reply: { id: number; text: string } | null = null;
    try {
      reply = await this.host!.answer(audio, controller.signal, (text, language) => {
        if (turn !== this.turn) return;
        if (!this.committed) {
          // The answer has begun: a new utterance is a new turn, not the rest of this one.
          this.committed = true;
          this.pending = undefined;
        }
        queue.add(text, language);
      }, () => {
        if (turn === this.turn) queue.clear();
      });
    } catch {
      reply = null;
    }
    if (turn !== this.turn) return; // interrupted: `pending` waits for the rest of the turn
    this.pending = undefined;
    // An answer that came without sentences (an error message from the page) is read whole.
    if (reply && queue.size === 0) queue.add(reply.text);
    queue.close();
    await speaking;
    if (turn === this.turn) {
      this.clearFillers();
      this.listen();
    }
  }

  /** Plays the turn's sentences in order, once the answer can be read without a stop. */
  private async speak(turn: number, queue: SpeechQueue): Promise<void> {
    let played = 0;
    // Held until the answer can be read without a pause between sentences; fillers cover it.
    await queue.ready();
    for (;;) {
      const item = await queue.take();
      if (turn !== this.turn || !item) break;
      if (!item.url) continue; // this sentence could not be read aloud; it is in the chat
      // A filler phrase that is playing finishes first; it is short.
      await this.filler;
      if (turn !== this.turn) return queue.done(item.url);
      this.clearFillers();
      this.state.set('botSpeaking');
      const result = await this.play(item.url);
      queue.done(item.url);
      played++;
      if (turn !== this.turn || result === 'stopped') return;
    }
    const cannot = this.fillers.get(this.t(CANNOT_SPEAK));
    if (turn === this.turn && !played && queue.size > 0 && cannot) {
      await this.filler;
      if (turn !== this.turn) return;
      this.clearFillers();
      this.state.set('botSpeaking');
      await this.play(cannot);
    }
  }

  /** Drops the current turn: no voice, no fillers, and no answer unless it has begun. */
  private interrupt(): void {
    this.turn++;
    if (!this.committed) this.controller?.abort();
    this.controller = undefined;
    this.committed = false;
    this.voice?.abort();
    this.voice = undefined;
    this.queue?.dispose();
    this.queue = undefined;
    this.clearFillers();
    clearTimeout(this.turnTimer);
    this.player.stop();
    this.ducked = false;
  }

  private listen(): void {
    this.state.set('listening');
    this.vad?.setMode('listening');
  }

  private async play(url: string): Promise<PlayResult> {
    this.vad?.setMode('botSpeaking');
    this.playStartedAt = Date.now();
    const result = await this.player.play(url);
    if (this.state() !== 'botSpeaking' && this.active) this.vad?.setMode('listening');
    return result;
  }

  // --- Filler phrases ------------------------------------------------------------

  private scheduleFillers(turn: number): void {
    this.clearFillers();
    this.fillerTimers = [
      setTimeout(() => this.playFiller(turn), CALL_SETTINGS.fillerAfterMs),
      setTimeout(() => this.playFiller(turn), CALL_SETTINGS.secondFillerAfterMs),
    ];
  }

  private playFiller(turn: number): void {
    if (turn !== this.turn || this.state() !== 'thinking' || this.talking || this.player.playing)
      return;
    const url = this.fillers.get(this.t(FILLERS[this.fillerCount % FILLERS.length]));
    if (!url) return;
    this.fillerCount++;
    const filler = (this.filler = this.play(url).finally(() => {
      if (this.filler === filler) this.filler = undefined;
    }));
  }

  private clearFillers(): void {
    this.fillerTimers.forEach(clearTimeout);
    this.fillerTimers = [];
  }

  private async loadFillers(): Promise<void> {
    await Promise.all(
      [...FILLERS, CANNOT_SPEAK]
        .map((key) => this.t(key))
        .filter((text) => !this.fillers.has(text))
        .map(async (text) => {
          try {
            this.fillers.set(text, URL.createObjectURL(await this.speech.speak(text)));
          } catch {
            // Without the phrase there is simply a silence while waiting.
          }
        }),
    );
  }
}
