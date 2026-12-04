import {
  afterNextRender,
  ApplicationRef,
  Component,
  computed,
  ElementRef,
  inject,
  Injector,
  OnDestroy,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatRippleModule } from '@angular/material/core';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Location } from '@angular/common';
import { ActivatedRoute, CanDeactivateFn, Router } from '@angular/router';
import { Auth, downloadDocument } from '../../shared/auth';
import { showToast } from '../../shared/toast';
import { AssistantApi, Question, Reply, StoredMessage } from './assistant-api';
import { formatDuration, Recorder, Recording, toBars } from './recorder';

/**
 * Microphone: idle (start screen or docked in the chat), ready (overlay opened, nothing
 * recorded yet), press (held down), locked (tapped once: hands-free), review (recorded,
 * not sent yet).
 */
export type RecState = 'idle' | 'ready' | 'press' | 'locked' | 'review';
/** Running transition: recording into the bin, its fade-out, sent, overlay closed. */
export type Anim = '' | 'trash' | 'out' | 'send' | 'close';

interface VoiceMessage {
  kind: 'voice';
  id: number;
  recording: Recording;
  bars: number[];
  transcript: string;
  /** Characters of the transcript shown so far (it types itself). */
  shown: number;
  transcribing: boolean;
  open: boolean;
  /** Just sent: grow the bubble out of the corner and the waveform bar by bar. */
  fresh: boolean;
}

interface TextMessage {
  kind: 'text';
  id: number;
  text: string;
  /** Document sent with the question (stored chats only). */
  document?: { id: number; filename: string };
}

interface AiMessage {
  kind: 'ai';
  id: number;
  typing: boolean;
  text: string;
  shown: number;
  hotline: boolean;
}

export type Message = VoiceMessage | TextMessage | AiMessage;

/** A tap shorter than this starts hands-free recording instead of push-to-talk. */
const TAP_MS = 350;
/** Swiping this far to the left while holding deletes the recording. */
const SWIPE_DELETE_PX = 110;
const STREAM_TICK_MS = 28;

const STATUS: Record<RecState, [string, string]> = {
  idle: [
    'Wie kann ich helfen?',
    'Halten Sie das Mikrofon gedrückt und sprechen Sie. Oder tippen Sie einmal, um freihändig zu sprechen.',
  ],
  ready: ['Ich höre gleich zu', 'Mikrofon gedrückt halten oder einmal tippen.'],
  press: ['', 'Ich höre zu. Loslassen, wenn Sie fertig sind.'],
  locked: ['', 'Ich höre zu. Tippen Sie zum Beenden.'],
  review: ['Aufnahme bereit', 'Anhören, löschen oder senden.'],
};

/**
 * Back (browser, Android or the header arrow) first steps back inside the assistant:
 * a recording is deleted, the microphone overlay closes, text input returns to voice.
 * Only then does it leave the page.
 */
export const stepBackBeforeLeaving: CanDeactivateFn<Assistant> = (assistant) =>
  !assistant.stepBack();

/** Voice-first KI-Assistent: record, review or delete, send; or type instead. */
@Component({
  selector: 'app-assistant',
  imports: [MatButtonModule, MatIconModule, MatRippleModule],
  providers: [Recorder],
  templateUrl: './assistant.html',
  styleUrl: './assistant.scss',
  host: {
    '[class.morphing]': 'morphing()',
    '[class.quiet-entrances]': 'quietEntrances()',
    '(document:keydown.escape)': 'goBack()',
  },
})
export class Assistant implements OnDestroy {
  private readonly router = inject(Router);
  private readonly location = inject(Location);
  private readonly appRef = inject(ApplicationRef);
  private readonly snackBar = inject(MatSnackBar);
  private readonly injector = inject(Injector);
  private readonly api = inject(AssistantApi);
  private readonly auth = inject(Auth);
  protected readonly recorder = inject(Recorder);

  private readonly draftInput = viewChild<ElementRef<HTMLInputElement>>('draftInput');

  constructor() {
    // The chat opens empty, so the backend must not see the turns of an earlier visit.
    this.api.newConversation();
    // /assistent?chat=<id>: a logged-in user continues a stored chat.
    const chatId = inject(ActivatedRoute).snapshot.queryParamMap.get('chat');
    if (chatId && this.auth.loggedIn()) void this.openChat(chatId);
  }

  private async openChat(chatId: string): Promise<void> {
    let stored: StoredMessage[];
    try {
      stored = await this.api.openChat(chatId);
    } catch {
      if (!this.destroyed) showToast(this.snackBar, 'Der Chat konnte nicht geladen werden');
      return;
    }
    if (this.destroyed) return;
    // Recordings are not stored: a spoken question comes back as its transcript.
    this.messages.set(
      stored.map((m): Message =>
        m.role === 'user'
          ? { kind: 'text', id: this.nextId++, text: m.text, document: m.document ?? undefined }
          : {
              kind: 'ai',
              id: this.nextId++,
              typing: false,
              text: m.text,
              shown: m.text.length,
              hotline: m.answer?.type === 'refer',
            },
      ),
    );
    if (stored.length) this.inputMode.set('text');
  }

  download(document: { id: number; filename: string }): void {
    downloadDocument(this.auth, document.id, document.filename).catch(() =>
      showToast(this.snackBar, 'Das Dokument konnte nicht geladen werden'),
    );
  }

  protected readonly messages = signal<Message[]>([]);
  protected readonly rec = signal<RecState>('idle');
  protected readonly anim = signal<Anim>('');
  protected readonly inputMode = signal<'voice' | 'text'>('voice');
  /** The text field is folding away before the switch back to voice. */
  protected readonly textClosing = signal(false);
  /** The start screen is morphing between voice and text (see morph()). */
  protected readonly morphing = signal(false);
  /**
   * Entrance animations are off during a morph and for a moment after: switched back
   * on too early, those with a delay would start again and the elements blink.
   */
  protected readonly quietEntrances = signal(false);
  protected readonly draft = signal('');
  /** Horizontal drag while holding the microphone, ≤ 0. */
  protected readonly dx = signal(0);
  protected readonly review = signal<Recording | null>(null);
  /** What plays: a voice message id or the recording under review. */
  protected readonly playing = signal<{ id: number | 'review'; pct: number } | null>(null);

  protected readonly empty = computed(() => this.messages().length === 0);
  protected readonly voice = computed(() => this.inputMode() === 'voice');
  protected readonly recording = computed(() => this.rec() === 'press' || this.rec() === 'locked');
  protected readonly elapsed = computed(() => formatDuration(this.recorder.elapsedMs()));

  protected readonly showStage = computed(
    () => (this.empty() && this.voice()) || this.rec() !== 'idle' || this.anim() !== '',
  );
  protected readonly leaving = computed(() => ['send', 'close', 'out'].includes(this.anim()));
  protected readonly deleting = computed(() => this.anim() === 'trash' || this.anim() === 'out');

  protected readonly micWrapClass = computed(() => {
    const anim = this.anim();
    if (anim === 'trash' || anim === 'out') return 'mic-away';
    if (anim === 'send' || anim === 'close') return 'mic-dock';
    return this.empty() ? 'mic-rise' : 'mic-undock';
  });

  protected readonly status = computed<[string, string]>(() => {
    if (this.deleting()) return ['Gelöscht', 'Die Aufnahme ist im Papierkorb.'];
    const [title, text] = STATUS[this.rec()];
    return [title || this.elapsed(), text];
  });

  protected readonly liveBars = computed(() =>
    this.recorder.live().map((level, i) => ({
      h: Math.round(4 + level * 28),
      c: i > 18 ? 'var(--ka-cyan)' : i > 9 ? 'var(--ka-blue)' : 'var(--ka-navy)',
    })),
  );

  protected readonly reviewBars = computed(() => {
    const recording = this.review();
    const pct = this.playing()?.id === 'review' ? this.playing()!.pct : 0;
    return toBars(recording?.levels ?? [], 34, 4, 26).map((h, i) => ({
      h,
      lit: (i / 34) * 100 < pct,
    }));
  });

  protected readonly swipeOpacity = computed(() => Math.max(0.25, 1 + this.dx() / 140));

  protected readonly fileBars = computed(() => toBars(this.review()?.levels ?? [], 14, 6, 24));

  private nextId = 1;
  private timers: ReturnType<typeof setTimeout>[] = [];
  private streamTimer?: ReturnType<typeof setInterval>;
  private audio?: HTMLAudioElement;
  private playFrame = 0;
  private destroyed = false;
  private sending = false;

  // Pointer gesture on the microphone.
  private downAt = 0;
  private startX: number | null = null;
  private ignoreUp = false;

  // --- Recording -------------------------------------------------------------

  onMicDown(event: PointerEvent): void {
    if (this.anim()) return;
    if (this.rec() === 'locked') {
      this.ignoreUp = true;
      void this.stopRecording();
      return;
    }
    if (this.rec() === 'review') return;
    (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
    this.ignoreUp = false;
    this.downAt = Date.now();
    this.startX = event.clientX;
    this.rec.set('press');
    this.dx.set(0);
    this.inputMode.set('voice');
    this.recorder.start().catch(() => this.micUnavailable());
  }

  onMicUp(): void {
    if (this.ignoreUp) {
      this.ignoreUp = false;
      return;
    }
    if (this.rec() !== 'press') return;
    if (Date.now() - this.downAt < TAP_MS) {
      this.rec.set('locked');
      this.dx.set(0);
    } else {
      void this.stopRecording();
    }
  }

  onMicMove(event: PointerEvent): void {
    if (this.rec() !== 'press' || this.startX === null) return;
    const dx = Math.min(0, event.clientX - this.startX);
    if (dx < -SWIPE_DELETE_PX) {
      this.startX = null;
      this.ignoreUp = true;
      this.trash();
    } else {
      this.dx.set(dx);
    }
  }

  onMicCancel(): void {
    if (this.rec() !== 'press') return;
    this.ignoreUp = true;
    this.trash();
  }

  async stopRecording(): Promise<void> {
    const recording = await this.recorder.stop();
    if (!recording) return this.micUnavailable();
    this.review.set(recording);
    this.rec.set('review');
    this.dx.set(0);
  }

  trash(): void {
    if (this.anim()) return;
    this.recorder.discard();
    this.stopPlayback();
    this.anim.set('trash');
    const reset = () => {
      this.anim.set('');
      this.rec.set('idle');
      this.dx.set(0);
      this.review.set(null);
      showToast(this.snackBar, 'Aufnahme gelöscht');
    };
    if (this.empty()) {
      this.later(reset, 1500);
    } else {
      this.later(() => this.anim.set('out'), 1450);
      this.later(reset, 1800);
    }
  }

  /** Closes the microphone overlay of the chat without recording. */
  closeStage(): void {
    if (this.anim() || this.empty() || this.rec() !== 'ready') return;
    this.anim.set('close');
    this.later(() => {
      this.anim.set('');
      this.rec.set('idle');
    }, 520);
  }

  private micUnavailable(): void {
    if (this.anim() || this.rec() === 'idle' || this.rec() === 'ready') return;
    this.recorder.discard();
    this.rec.set(this.empty() ? 'idle' : 'ready');
    this.dx.set(0);
    showToast(this.snackBar, 'Kein Zugriff auf das Mikrofon');
  }

  // --- Sending ---------------------------------------------------------------

  async sendVoice(): Promise<void> {
    if (this.anim() || this.sending) return;
    this.sending = true;
    const recording = this.recording() ? await this.recorder.stop() : this.review();
    this.sending = false;
    if (!recording) return this.micUnavailable();
    this.stopPlayback();
    const id = this.nextId++;
    this.messages.update((list) => [
      ...list,
      {
        kind: 'voice',
        id,
        recording,
        bars: toBars(recording.levels, 30, 5, 30),
        transcript: '',
        shown: 0,
        transcribing: true,
        open: true,
        fresh: true,
      },
    ]);
    this.anim.set('send');
    this.later(() => {
      this.anim.set('');
      this.rec.set('idle');
      this.dx.set(0);
      this.review.set(null);
    }, 650);
    void this.answer({ audio: recording.blob }, id);
  }

  sendText(): void {
    const text = this.draft().trim();
    if (!text) return;
    this.messages.update((list) => [...list, { kind: 'text', id: this.nextId++, text }]);
    this.draft.set('');
    void this.answer({ text });
  }

  /** Typing dots while waiting, then the transcript and the answer type themselves. */
  private async answer(question: Question, voiceId?: number): Promise<void> {
    const aiId = this.nextId++;
    this.later(
      () => {
        if (this.messages().some((m) => m.id === aiId)) return;
        this.messages.update((list) => [
          ...list,
          { kind: 'ai', id: aiId, typing: true, text: '', shown: 0, hotline: false },
        ]);
      },
      voiceId === undefined ? 500 : 700,
    );

    let reply: Reply;
    try {
      reply = await this.api.ask(question);
    } catch {
      reply = {
        transcript: '',
        answer: 'Entschuldigung, das hat nicht geklappt. Bitte versuchen Sie es noch einmal.',
        offerHotline: false,
      };
    }
    if (this.destroyed) return;

    let delay = 0;
    if (voiceId !== undefined) {
      this.updateMessage(voiceId, (m) =>
        m.kind === 'voice'
          ? { ...m, transcribing: false, transcript: reply.transcript, shown: 0 }
          : m,
      );
      this.ensureStream();
      delay = Math.ceil(reply.transcript.length / 2) * STREAM_TICK_MS + 250;
    }
    this.later(() => {
      const ai: AiMessage = {
        kind: 'ai',
        id: aiId,
        typing: false,
        text: reply.answer,
        shown: 0,
        hotline: reply.offerHotline,
      };
      this.messages.update((list) =>
        list.some((m) => m.id === aiId) ? list.map((m) => (m.id === aiId ? ai : m)) : [...list, ai],
      );
      this.ensureStream();
    }, delay);
  }

  private ensureStream(): void {
    if (this.streamTimer) return;
    this.streamTimer = setInterval(() => {
      let changed = false;
      const next = this.messages().map((m) => {
        if (m.kind === 'ai' && !m.typing && m.shown < m.text.length) {
          changed = true;
          return { ...m, shown: m.shown + 3 };
        }
        if (m.kind === 'voice' && !m.transcribing && m.shown < m.transcript.length) {
          changed = true;
          return { ...m, shown: m.shown + 2 };
        }
        return m;
      });
      if (!changed) {
        clearInterval(this.streamTimer);
        this.streamTimer = undefined;
        return;
      }
      this.messages.set(next);
    }, STREAM_TICK_MS);
  }

  toggleTranscript(id: number): void {
    this.updateMessage(id, (m) => (m.kind === 'voice' ? { ...m, open: !m.open, fresh: false } : m));
  }

  // --- Text <-> voice --------------------------------------------------------

  toText(): void {
    if (this.anim() || this.morphing()) return;
    const update = () => {
      this.inputMode.set('text');
      this.textClosing.set(false);
      this.rec.set('idle');
    };
    const focus = () => this.draftInput()?.nativeElement.focus();
    if (this.empty()) {
      void this.morph(update).then(focus);
    } else {
      update();
      afterNextRender(focus, { injector: this.injector });
    }
  }

  toVoice(): void {
    if (this.textClosing() || this.morphing()) return;
    if (this.empty()) {
      void this.morph(() => {
        this.inputMode.set('voice');
        this.rec.set('idle');
      });
      return;
    }
    // In the chat the field folds away, then the microphone overlay opens.
    this.textClosing.set(true);
    this.later(() => {
      this.inputMode.set('voice');
      this.textClosing.set(false);
      this.rec.set(this.empty() ? 'idle' : 'ready');
    }, 260);
  }

  /**
   * Start screen, voice <-> text: matching elements morph into each other with a view
   * transition (names and timing in assistant.scss and styles.scss): the big microphone
   * becomes the mic button, "Lieber schreiben" the text field, the title moves.
   * Without view transitions, or with reduced motion, the screens simply switch.
   */
  private morph(update: () => void): Promise<void> {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (typeof document.startViewTransition !== 'function' || reduced) {
      update();
      return Promise.resolve();
    }
    // Names on and entrance animations off before the old state is captured.
    this.morphing.set(true);
    this.quietEntrances.set(true);
    this.appRef.tick();
    const transition = document.startViewTransition(() => {
      update();
      this.appRef.tick();
    });
    return transition.finished.finally(() => {
      this.morphing.set(false);
      this.later(() => this.quietEntrances.set(false), 1000);
    });
  }

  // --- Playback --------------------------------------------------------------

  togglePlay(id: number | 'review', recording: Recording): void {
    if (this.playing()?.id === id) {
      this.stopPlayback();
      return;
    }
    this.stopPlayback();
    const audio = (this.audio ??= new Audio());
    audio.src = recording.url;
    audio.onended = () => this.stopPlayback();
    void audio.play()?.catch(() => this.stopPlayback());
    this.playing.set({ id, pct: 0 });
    const frame = () => {
      const pct = Math.min(100, ((audio.currentTime * 1000) / recording.durationMs) * 100);
      this.playing.set({ id, pct });
      this.playFrame = requestAnimationFrame(frame);
    };
    this.playFrame = requestAnimationFrame(frame);
  }

  playPct(id: number): number {
    const playing = this.playing();
    return playing?.id === id ? playing.pct : 0;
  }

  playTime(m: VoiceMessage): string {
    const pct = this.playPct(m.id);
    const ms =
      this.playing()?.id === m.id ? (pct / 100) * m.recording.durationMs : m.recording.durationMs;
    return formatDuration(ms);
  }

  private stopPlayback(): void {
    cancelAnimationFrame(this.playFrame);
    this.audio?.pause();
    this.playing.set(null);
  }

  // --- Navigation and housekeeping ------------------------------------------

  /** Header arrow and Escape: one step back, or leave when there is nothing to undo. */
  goBack(): void {
    if (!this.stepBack()) this.leave();
  }

  /**
   * Undoes the innermost open step. Returns false when nothing is open, so going back
   * means leaving the assistant. While an animation runs, back waits (returns true).
   */
  stepBack(): boolean {
    if (this.anim() || this.sending || this.morphing() || this.textClosing()) return true;
    switch (this.rec()) {
      case 'press':
      case 'locked':
      case 'review':
        this.trash();
        return true;
      case 'ready':
        this.closeStage();
        return true;
    }
    if (!this.voice() && this.empty()) {
      this.toVoice();
      return true;
    }
    return false;
  }

  /** Back to where the chat was opened from: through the history if possible. */
  private leave(): void {
    if (this.router.lastSuccessfulNavigation()?.previousNavigation) {
      this.location.back();
    } else {
      void this.router.navigateByUrl(this.auth.loggedIn() ? '/konto' : '/', { replaceUrl: true });
    }
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.clearTimers();
    this.stopPlayback();
    this.audio?.removeAttribute('src');
  }

  protected readonly formatDuration = formatDuration;

  private updateMessage(id: number, change: (m: Message) => Message): void {
    this.messages.update((list) => list.map((m) => (m.id === id ? change(m) : m)));
  }

  private later(fn: () => void, ms: number): void {
    this.timers.push(setTimeout(fn, ms));
  }

  private clearTimers(): void {
    this.timers.forEach(clearTimeout);
    this.timers = [];
    clearInterval(this.streamTimer);
    this.streamTimer = undefined;
  }
}
