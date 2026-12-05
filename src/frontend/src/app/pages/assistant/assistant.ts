import {
  afterNextRender,
  afterRenderEffect,
  ChangeDetectorRef,
  Component,
  computed,
  ElementRef,
  inject,
  Injector,
  OnDestroy,
  signal,
  viewChild,
} from '@angular/core';
import { MatBottomSheet, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatRippleModule } from '@angular/material/core';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule, MatMenuTrigger } from '@angular/material/menu';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Location, NgTemplateOutlet } from '@angular/common';
import { DomSanitizer } from '@angular/platform-browser';
import { ActivatedRoute, CanDeactivateFn, Router } from '@angular/router';
import { Capacitor } from '@capacitor/core';
import { I18n, MessageKey } from '../../i18n/i18n';
import { Cues } from '../../shared/cues';
import { MicGlyph } from '../../shared/mic-glyph';
import { Auth, downloadDocument } from '../../shared/auth';
import { showToast } from '../../shared/toast';
import { AssistantApi, Exchange, Question, Rating, RatingDetails, Reply, SourceLink, sourceLinks, StoredMessage } from './assistant-api';
import { CallBar } from './call-bar';
import { openDocumentPicker } from './document-picker';
import { listDocuments } from '../../shared/documents';
import { Conversation } from './conversation';
import { chipsThatFit } from './file-rows';
import { AudioPlayer } from './player';
import { openRatingSheet, RatingSheet } from './rating-sheet/rating-sheet';
import {
  canRecord,
  formatDuration,
  liveIssue,
  MicError,
  micErrorOf,
  MicPermission,
  micPermission,
  Recorder,
  Recording,
  recordingIssue,
  toBars,
} from './recorder';
import { SpeechApi, SpeechError } from './speech-api';
import { encodeWav, loudness } from './wav';

/**
 * Microphone: idle, press (held down), locked (tapped once: hands-free), review
 * (recorded, not sent yet). It stays in one place, big, at the bottom centre.
 */
export type RecState = 'idle' | 'press' | 'locked' | 'review';

/**
 * The line next to the microphone that is not the plain status: asking for access,
 * why access failed and how to fix it, or what was wrong with a recording.
 */
export type Notice = 'primer' | 'granted' | MicError | 'short' | 'silent' | 'noisy';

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
  /** Just sent: grow the bubble from the microphone and the waveform bar by bar. */
  fresh: boolean;
  attachments: Attachment[];
  /** The user's stored documents the question is about ("Meine Dokumente"). */
  documents?: StoredRef[];
  /**
   * In a call, the caller went on speaking before the answer began: this turn waits for
   * the rest, which is added to its recording, and is then sent as one question.
   */
  continuing?: boolean;
}

/** A document stored in the backend, by its id (GET /documents). */
export interface StoredRef {
  id: number;
  filename: string;
}

/** A PDF or photo added to a question. */
export interface Attachment {
  id: number;
  file: File;
  name: string;
  kind: FileKind;
  /** Object URL: the image thumbnail, and the link that opens the sent file. */
  url: string;
  /** The browser cannot draw this image (HEIC or DNG outside Safari): show an icon. */
  noPreview?: boolean;
}

export type FileKind = 'pdf' | 'image';

interface TextMessage {
  kind: 'text';
  id: number;
  text: string;
  attachments: Attachment[];
  /**
   * Stored documents the question is about: picked from "Meine Dokumente", or the ones
   * sent with it in a stored chat reopened later. Downloaded from the backend.
   */
  documents?: StoredRef[];
  /** From a stored chat: already there when the chat opens, without an entrance animation. */
  restored?: boolean;
}

interface AiMessage {
  kind: 'ai';
  id: number;
  /** The answer is being prepared: the bubble shows a general working line. */
  working: boolean;
  text: string;
  shown: number;
  /** The text so far is a preview: the backend is still writing the answer. */
  streaming?: boolean;
  hotline: boolean;
  /** From a stored chat: already there when the chat opens, without an entrance animation. */
  restored?: boolean;
  /** The pages the answer rests on, linked below the text once it is written out. */
  sources: SourceLink[];
  /** What the person can do next, below the text once it is written out. */
  nextStep?: string;
  /** The limits of the answer (assumptions of a calculation), below the next step. */
  uncertainty?: string;
  /** The backend's id of the answer; without it (an error reply) there is nothing to rate. */
  turnId?: string;
  /** The person's rating, shown on the thumbs. */
  rating?: Rating;
  /** The answer asks for a document that did not come: buttons below it send one. */
  askDocument?: boolean;
  /** The question answered, as the backend names it; for documents sent alone the one they answer. */
  question?: string;
}

export type Message = VoiceMessage | TextMessage | AiMessage;

/** Upload limit per file, like the backend's audio limit. */
const MAX_FILE_MB = 15;
/** Files and stored documents per question, like the backend's MAX_DOCUMENTS. */
const MAX_FILES = 10;
/** Rows of files to send above the input, and their gap (`.pending-files` in the styles). */
const FILE_ROWS = 2;
const FILE_GAP = 8;

/** Accepted files: PDF documents and photos. `accept=` only filters the picker. */
const FILE_TYPES: Record<string, { kind: FileKind; mime: string[] }> = {
  pdf: { kind: 'pdf', mime: ['application/pdf'] },
  jpg: { kind: 'image', mime: ['image/jpeg'] },
  jpeg: { kind: 'image', mime: ['image/jpeg'] },
  png: { kind: 'image', mime: ['image/png'] },
  heic: { kind: 'image', mime: ['image/heic', 'image/heic-sequence'] },
  heif: { kind: 'image', mime: ['image/heif', 'image/heif-sequence'] },
  dng: { kind: 'image', mime: ['image/x-adobe-dng', 'image/dng'] },
};
export const FILE_ACCEPT = [
  ...Object.keys(FILE_TYPES).map((ext) => '.' + ext),
  ...new Set(Object.values(FILE_TYPES).flatMap((t) => t.mime)),
].join(',');

/** Extension of a file name, lower case, '' if none. */
function extensionOf(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
}

/**
 * The accepted type of a file, or null. A known extension decides (phones often send
 * HEIC and DNG without a MIME type); a file without one is judged by its MIME type.
 * A MIME type that contradicts the extension (virus.exe renamed to .pdf, sent as
 * application/x-msdownload) is refused.
 */
export function fileTypeOf(file: File): { ext: string; kind: FileKind } | null {
  const ext = extensionOf(file.name);
  const mime = file.type.toLowerCase();
  if (ext) {
    const type = FILE_TYPES[ext];
    if (!type) return null;
    const vague = !mime || mime === 'application/octet-stream';
    return vague || type.mime.includes(mime) ? { ext, kind: type.kind } : null;
  }
  const match = Object.entries(FILE_TYPES).find(([, t]) => t.mime.includes(mime));
  return match ? { ext: match[0], kind: match[1].kind } : null;
}

type Rejection = { name: string; reason: 'type' | 'size' | 'count'; mb?: string };

/** A tap shorter than this starts hands-free recording instead of push-to-talk. */
const TAP_MS = 350;
/** Swiping this far to the left while holding deletes the recording. */
const SWIPE_DELETE_PX = 110;
const STREAM_TICK_MS = 28;

/** The sentences of a text, split where the backend's checks split them: an end mark, then a space. */
function sentencesOf(text: string): string[] {
  return text
    .split(SENTENCE_END)
    .map((part) => part.trim())
    .filter(Boolean);
}

/** After . ! ? or …, but not the full stop of a date ("ab dem 1. Januar"); as in src/tts/api.py. */
const SENTENCE_END =
  /(?<=[.!?…])(?<!\d\.)\s+|(?<=\d\.)\s+(?=\S+[\s.,;:!?])(?!(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b)/;

/** What text says after the words of said, or null if it does not start with them; spaces do not count. */
function restAfter(text: string, said: string): string | null {
  let i = 0;
  for (const char of said) {
    if (/\s/.test(char)) continue;
    while (i < text.length && /\s/.test(text[i])) i++;
    if (text[i] !== char) return null;
    i++;
  }
  return text.slice(i);
}

/** How many characters two texts have in common at their start. */
function sameStart(a: string, b: string): number {
  let length = 0;
  while (length < a.length && length < b.length && a[length] === b[length]) length++;
  return length;
}

/**
 * Shown in turn while an answer is prepared: that we are working on it, nothing about
 * what was understood. The last one stays if it takes longer.
 */
const WORKING: MessageKey[] = ['progress.working', 'progress.checking', 'progress.almost'];
const WORKING_MS = 2200;

/** Line next to the microphone per state, when there is no notice. */
const STATUS: Record<RecState, MessageKey> = {
  idle: 'status.idle.text',
  press: 'status.press.text',
  locked: 'status.locked.text',
  review: 'status.review.text',
};

/** Icon in front of a notice; notices without one are plain information. */
const NOTICE_ICON: Record<Notice, string> = {
  primer: 'mic',
  granted: 'check_circle',
  denied: 'mic_off',
  nodevice: 'mic_off',
  busy: 'mic_off',
  unsupported: 'mic_off',
  short: 'timer',
  silent: 'volume_off',
  noisy: 'graphic_eq',
};

/** Which notices are problems (shown in red), not information. */
const PROBLEMS = new Set<Notice>(['denied', 'nodevice', 'busy', 'unsupported', 'short', 'silent']);

/**
 * Where to turn the microphone back on: the steps differ per platform, and in the
 * iOS and Android app (Capacitor) they go through the phone's settings, not a browser.
 */
function platform(): 'ios' | 'android' | 'desktop' | 'iosApp' | 'androidApp' {
  const native = Capacitor.getPlatform();
  if (native === 'ios') return 'iosApp';
  if (native === 'android') return 'androidApp';
  const ua = navigator.userAgent;
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) {
    return 'ios';
  }
  return /Android/.test(ua) ? 'android' : 'desktop';
}

/**
 * Back (browser, Android or the header arrow) first steps back inside the assistant:
 * an open sheet closes, a call ends, a recording is deleted, text input goes back to
 * voice. Only then does it leave the page.
 */
export const stepBackBeforeLeaving: CanDeactivateFn<Assistant> = (assistant) =>
  !assistant.stepBack();

/** Voice-first assistant Salus: record, review or delete, send; or type instead. */
@Component({
  selector: 'app-assistant',
  imports: [
    CallBar,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
    MatRippleModule,
    MicGlyph,
    NgTemplateOutlet,
  ],
  providers: [Recorder, Conversation, AudioPlayer],
  templateUrl: './assistant.html',
  styleUrl: './assistant.scss',
  host: {
    '(document:keydown.escape)': 'onEscape($event)',
  },
})
export class Assistant implements OnDestroy {
  private readonly router = inject(Router);
  private readonly location = inject(Location);
  private readonly snackBar = inject(MatSnackBar);
  private readonly bottomSheet = inject(MatBottomSheet);
  private readonly injector = inject(Injector);
  private readonly cdr = inject(ChangeDetectorRef);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly api = inject(AssistantApi);
  protected readonly auth = inject(Auth);
  private readonly speech = inject(SpeechApi);
  private readonly i18n = inject(I18n);
  protected readonly t = this.i18n.t;
  protected readonly recorder = inject(Recorder);
  protected readonly conversation = inject(Conversation);
  protected readonly cues = inject(Cues);

  private readonly draftInput = viewChild<ElementRef<HTMLInputElement>>('draftInput');
  private readonly attachTrigger = viewChild('attachTrigger', { read: MatMenuTrigger });

  protected readonly messages = signal<Message[]>([]);
  protected readonly rec = signal<RecState>('idle');
  /** Pressed, waiting for the microphone (and, the first time, the browser's prompt). */
  protected readonly starting = signal(false);
  protected readonly inputMode = signal<'voice' | 'text'>('voice');
  protected readonly access = signal<MicPermission>('unknown');
  protected readonly notice = signal<Notice | null>(null);
  protected readonly draft = signal('');
  /** Files waiting to be sent with the next question. */
  protected readonly attachments = signal<Attachment[]>([]);
  /** Documents from "Meine Dokumente" for the next question, sent along with the files. */
  protected readonly linked = signal<StoredRef[]>([]);
  protected readonly pendingCount = computed(() => this.linked().length + this.attachments().length);
  /** How many of them fit in FILE_ROWS rows next to the "+N" chip; the rest show when opened. */
  protected readonly filesShown = signal(MAX_FILES);
  protected readonly filesOpen = signal(false);
  private readonly pendingList = viewChild<ElementRef<HTMLUListElement>>('pendingList');
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  /** Files waiting to be sent and notices, floating over the chat just above the dock. */
  private readonly dockFloat = viewChild<ElementRef<HTMLElement>>('dockFloat');
  /** Width of the "+N" chip, kept from when it was last on screen. */
  private moreWidth = 48;
  private readonly onResize = (): void => this.fitFiles();
  /**
   * Questions whose answer has not fully arrived. While one is pending nothing more is
   * sent (recording and typing still work): the next question then goes out with this
   * one and its answer in the history, and the answers stay in order.
   */
  protected readonly answering = signal(0);
  protected readonly canSend = computed(
    () => !!this.draft().trim() || this.attachments().length > 0 || this.linked().length > 0,
  );
  private readonly objectUrls = new Set<string>();
  /** Camera photos so far, to name them Foto 1.jpg, Foto 2.jpg, … */
  private photoCount = 0;
  /** Horizontal drag while holding the microphone, ≤ 0. */
  protected readonly dx = signal(0);
  protected readonly review = signal<Recording | null>(null);
  /** What plays: a voice message id or the recording under review. */
  protected readonly playing = signal<{ id: number | 'review'; pct: number } | null>(null);
  /** The answer read aloud (src/tts): its audio is loading, or it plays. */
  protected readonly reading = signal<{ id: number; loading: boolean } | null>(null);
  /** A hands-free conversation is running (conversation.ts). */
  protected readonly inCall = computed(() => this.conversation.state() !== 'off');

  /** The sent file shown full screen in the app (see openFile), or null. */
  protected readonly viewing = signal<Attachment | null>(null);
  protected readonly viewingUrl = computed(() => {
    const file = this.viewing();
    return file ? this.sanitizer.bypassSecurityTrustResourceUrl(file.url) : null;
  });
  protected readonly empty = computed(() => this.messages().length === 0);
  protected readonly voice = computed(() => this.inputMode() === 'voice');
  /** A notice that comes with buttons: shown as a card above the dock, not in it. */
  protected readonly actionNotice = computed(() => {
    const notice = this.recording() ? null : this.notice();
    return notice === 'primer' || notice === 'denied' || notice === 'busy' ? notice : null;
  });
  /**
   * Typing: the compact row (+ · field · microphone) and nothing below it. It stays when
   * the keyboard closes; the microphone in the row goes back to voice.
   */
  protected readonly typing = computed(() => !this.voice() && this.rec() === 'idle');
  protected readonly recording = computed(() => this.rec() === 'press' || this.rec() === 'locked');
  protected readonly elapsed = computed(() => formatDuration(this.recorder.elapsedMs()));

  /** Silence or noise while recording, said before the user lets go. */
  protected readonly liveProblem = computed(() =>
    this.recording() && !this.starting()
      ? liveIssue(this.recorder.live(), this.recorder.elapsedMs())
      : null,
  );

  /** The line next to the microphone: a live hint, a notice, or the status. */
  protected readonly line = computed<{ text: string; icon: string | null; problem: boolean }>(
    () => {
      const live = this.liveProblem();
      if (live) {
        const key = live === 'silent' ? 'live.silent' : 'live.noisy';
        return { text: this.t(key), icon: NOTICE_ICON[live], problem: live === 'silent' };
      }
      if (this.recording() && this.starting() && this.access() !== 'granted') {
        return { text: this.t('mic.primer'), icon: 'mic', problem: false };
      }
      const notice = this.recording() ? null : this.notice();
      if (notice) {
        return {
          text: this.noticeText(notice),
          icon: NOTICE_ICON[notice],
          problem: PROBLEMS.has(notice),
        };
      }
      return { text: this.t(STATUS[this.rec()]), icon: null, problem: false };
    },
  );

  protected readonly liveBars = computed(() =>
    this.recorder.live().map((level, i) => ({
      h: Math.round(4 + level * 24),
      c: i > 18 ? 'var(--ka-cyan)' : i > 9 ? 'var(--ka-blue)' : 'var(--ka-navy)',
    })),
  );

  protected readonly reviewBars = computed(() => {
    const recording = this.review();
    const pct = this.playing()?.id === 'review' ? this.playing()!.pct : 0;
    return toBars(recording?.levels ?? [], 30, 4, 24).map((h, i) => ({
      h,
      lit: (i / 30) * 100 < pct,
    }));
  });

  /** The bin on the left shows up as the finger slides towards it. */
  protected readonly swipe = computed(() => Math.min(1, -this.dx() / SWIPE_DELETE_PX));

  private nextId = 1;
  private streamTimer?: ReturnType<typeof setInterval>;
  private workTimer?: ReturnType<typeof setInterval>;
  /** Which WORKING line shows now. */
  private readonly workStep = signal(0);
  protected readonly workingText = computed(() =>
    this.t(WORKING[Math.min(this.workStep(), WORKING.length - 1)]),
  );
  private audio?: HTMLAudioElement;
  /** Spoken answers already fetched, by message id: reading again costs no TTS time. */
  private readonly answerAudio = new Map<number, string>();
  private playFrame = 0;
  private destroyed = false;
  private sending = false;
  /** The call's voice bubble waiting for the rest of its turn (see continueTurn). */
  private continued?: number;

  // Pointer gesture on the microphone.
  private downAt = 0;
  private startX: number | null = null;
  private ignoreUp = false;

  constructor() {
    // The files to send take at most FILE_ROWS rows: measured again when the list or the width changes.
    afterRenderEffect(() => {
      if (!this.pendingCount()) this.filesOpen.set(false);
      this.pendingList();
      this.fitFiles();
    });
    // What floats above the dock covers the bottom of the chat: --ka-float is its height,
    // kept free below the start screen and the last message (assistant.scss).
    afterRenderEffect((onCleanup) => {
      const float = this.dockFloat()?.nativeElement;
      const host = this.host.nativeElement;
      if (!float || typeof ResizeObserver === 'undefined') {
        host.style.removeProperty('--ka-float');
        return;
      }
      const observer = new ResizeObserver(() =>
        host.style.setProperty('--ka-float', `${float.offsetHeight}px`),
      );
      observer.observe(float);
      onCleanup(() => observer.disconnect());
    });
    window.addEventListener('resize', this.onResize);
    // The chat opens empty, so the backend must not see the turns of an earlier visit.
    this.api.newConversation();
    // /assistent?chat=<id>: a logged-in user continues a stored chat.
    const query = inject(ActivatedRoute).snapshot.queryParamMap;
    const chatId = query.get('chat');
    if (chatId && this.auth.loggedIn()) void this.openChat(chatId);
    // /assistent?document=<id>: "Fragen" in Meine Dokumente, a new chat about that document.
    const documentId = Number(query.get('document'));
    if (!chatId && documentId && this.auth.loggedIn()) void this.linkDocument(documentId);
    // A new chat of a logged-in user starts with all their documents; they remove what is not needed.
    else if (!chatId && this.auth.loggedIn()) void this.linkAllDocuments();
    void micPermission((state) => this.onPermissionChange(state)).then((state) => {
      if (!this.destroyed) this.access.set(state);
    });
  }

  // --- Stored chats (logged in) ------------------------------------------------

  private async openChat(chatId: string): Promise<void> {
    let stored: StoredMessage[];
    try {
      stored = await this.api.openChat(chatId);
    } catch {
      if (!this.destroyed) showToast(this.snackBar, this.t('chat.loadFailed'));
      return;
    }
    if (this.destroyed) return;
    // Recordings are not stored: a spoken question comes back as its transcript.
    this.messages.set(
      stored.map((m): Message =>
        m.role === 'user'
          ? {
              kind: 'text',
              id: this.nextId++,
              text: m.text,
              attachments: [],
              documents: m.documents,
              restored: true,
            }
          : {
              kind: 'ai',
              id: this.nextId++,
              working: false,
              text: m.text,
              shown: m.text.length,
              hotline: m.answer?.type === 'refer',
              sources: m.answer ? sourceLinks(m.answer) : [],
              restored: true,
            },
      ),
    );
    if (stored.length) this.inputMode.set('text');
    // A reopened chat has been greeted already: Salus does not greet again mid-conversation.
    if (stored.some((m) => m.role !== 'user')) this.greeted = true;
  }

  private async linkDocument(id: number): Promise<void> {
    try {
      const document = (await listDocuments(this.auth)).find((d) => d.id === id);
      if (document && !this.destroyed) {
        // "Fragen" in Meine Dokumente: the person asks about it in writing.
        this.inputMode.set('text');
        this.link([document]);
      }
    } catch {
      if (!this.destroyed) showToast(this.snackBar, this.t('documents.failed'));
    }
  }

  /** All stored documents, the newest first and at most MAX_FILES, without leaving the start screen. */
  private async linkAllDocuments(): Promise<void> {
    try {
      const documents = (await listDocuments(this.auth)).slice(0, MAX_FILES);
      if (this.destroyed || this.messages().length || this.linked().length) return;
      this.linked.set(documents.map((d) => ({ id: d.id, filename: d.filename })));
    } catch {
      // Not an error the user asked for: the chat works without them.
    }
  }

  download(document: StoredRef): void {
    downloadDocument(this.auth, document.id, document.filename).catch(() =>
      showToast(this.snackBar, this.t('files.downloadFailed')),
    );
  }

  // --- Microphone access -------------------------------------------------------

  /** Changed in the site settings while the page is open. */
  private onPermissionChange(state: MicPermission): void {
    this.access.set(state);
    const notice = this.notice();
    if (state === 'granted' && (notice === 'denied' || notice === 'primer')) {
      this.notice.set('granted');
    }
  }

  /** The browser's prompt, after our line saying why. Records nothing yet. */
  requestAccess(): void {
    if (this.starting()) return;
    this.starting.set(true);
    this.recorder.requestAccess().then(
      () => {
        this.starting.set(false);
        this.access.set('granted');
        this.notice.set('granted');
        this.cues.play('send');
      },
      (error) => this.micFailed(micErrorOf(error)),
    );
  }

  /** Try again after a failure: asks the browser again (it may still refuse at once). */
  retry(): void {
    this.notice.set(null);
    this.requestAccess();
  }

  private micFailed(kind: MicError): void {
    this.recorder.discard();
    this.starting.set(false);
    this.rec.set('idle');
    this.dx.set(0);
    if (kind === 'denied') this.access.set('denied');
    this.notice.set(kind);
    this.cues.play('problem');
  }

  /**
   * Whether to record now. The first time, the line next to the microphone first says
   * why it is needed; the next press (or "Allow") brings up the browser's prompt.
   */
  private mayRecord(): boolean {
    if (!canRecord()) {
      this.micFailed('unsupported');
      return false;
    }
    if (this.access() === 'prompt') {
      if (this.notice() === 'primer') this.requestAccess();
      else this.notice.set('primer');
      return false;
    }
    if (this.access() === 'denied') {
      // Blocked in the site settings: the browser would refuse without asking.
      this.notice.set('denied');
      this.cues.play('problem');
      return false;
    }
    return true;
  }

  private noticeText(notice: Notice): string {
    switch (notice) {
      case 'denied':
        return `${this.t('mic.denied')} ${this.t(`mic.howTo.${platform()}` as const)}`;
      case 'nodevice':
      case 'busy':
      case 'unsupported':
      case 'primer':
      case 'granted':
        return this.t(`mic.${notice}` as const);
      default:
        return this.t(`issue.${notice}` as const);
    }
  }

  // --- Recording -------------------------------------------------------------

  onMicDown(event: PointerEvent): void {
    if (this.inCall()) return;
    if (this.rec() === 'locked') {
      this.ignoreUp = true;
      void this.stopRecording();
      return;
    }
    if (this.rec() !== 'idle' || this.starting() || this.sending) return;
    this.ignoreUp = true;
    if (!this.mayRecord()) return;
    (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
    this.ignoreUp = false;
    this.downAt = Date.now();
    this.startX = event.clientX;
    this.begin('press');
  }

  /** Keyboard and screen readers: Enter or Space toggles hands-free recording. */
  onMicKey(event: Event): void {
    event.preventDefault();
    if (this.inCall()) return;
    if (this.rec() === 'locked') {
      void this.stopRecording();
    } else if (this.rec() === 'idle' && !this.starting() && this.mayRecord()) {
      this.begin('locked');
    }
  }

  private begin(mode: 'press' | 'locked'): void {
    this.notice.set(null);
    this.stopPlayback();
    this.rec.set(mode);
    this.dx.set(0);
    this.starting.set(true);
    this.recorder.start().then(
      () => {
        this.starting.set(false);
        this.access.set('granted');
        this.cues.play('start');
      },
      (error) => this.micFailed(micErrorOf(error)),
    );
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

  /**
   * Stops and checks the recording. Too short or silent: not worth sending, the line
   * next to the microphone says why. Noisy: kept for review, with a warning.
   */
  async stopRecording(): Promise<Recording | null> {
    if (!this.recording()) return null;
    const recording = await this.recorder.stop();
    this.dx.set(0);
    if (!recording) return null; // Never started: micFailed already said why.
    const issue = recordingIssue(recording.levels, recording.durationMs);
    if (issue === 'short' || issue === 'silent') {
      this.rec.set('idle');
      this.notice.set(issue);
      this.cues.play('problem');
      return null;
    }
    this.cues.play('stop');
    this.notice.set(issue);
    this.review.set(recording);
    this.rec.set('review');
    return recording;
  }

  trash(): void {
    this.recorder.discard();
    this.stopPlayback();
    // Files can be picked before recording, so they stay: each chip has its own ✕.
    this.rec.set('idle');
    this.starting.set(false);
    this.dx.set(0);
    this.review.set(null);
    this.notice.set(null);
    this.cues.play('stop');
    showToast(this.snackBar, this.t('rec.deleted'));
  }

  // --- Sending ---------------------------------------------------------------

  async sendVoice(): Promise<void> {
    if (this.sending) return;
    if (this.answering()) {
      // Not yet: a recording still running is stopped and kept for review, to send later.
      if (this.recording()) await this.stopRecording();
      return;
    }
    this.sending = true;
    const recording = this.recording() ? await this.stopRecording() : this.review();
    this.sending = false;
    if (!recording) return;
    this.stopPlayback();
    this.cues.play('send');
    const id = this.nextId++;
    const attachments = this.attachments();
    const documents = this.linked();
    this.attachments.set([]);
    this.linked.set([]);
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
        open: false,
        fresh: true,
        attachments,
        documents,
      },
    ]);
    const files = attachments.map((a) => a.file);
    void this.answer(
      {
        audio: recording.blob,
        ...(files.length ? { files } : {}),
        ...(documents.length ? { documentIds: documents.map((d) => d.id) } : {}),
      },
      id,
    );
    this.rec.set('idle');
    this.dx.set(0);
    this.review.set(null);
    this.notice.set(null);
  }

  sendText(): void {
    if (!this.canSend() || this.answering()) return;
    const text = this.draft().trim();
    const attachments = this.attachments();
    const documents = this.linked();
    this.cues.play('send');
    this.messages.update((list) => [
      ...list,
      { kind: 'text', id: this.nextId++, text, attachments, documents },
    ]);
    this.draft.set('');
    this.attachments.set([]);
    this.linked.set([]);
    this.notice.set(null);
    void this.answer({
      text,
      ...(attachments.length ? { files: attachments.map((a) => a.file) } : {}),
      ...(documents.length ? { documentIds: documents.map((d) => d.id) } : {}),
    });
  }

  // --- Attachments -----------------------------------------------------------

  /** Files from the document picker or the camera. */
  addFiles(input: HTMLInputElement, fromCamera = false): void {
    const send = this.sendPicked;
    this.sendPicked = false;
    const files = Array.from(input.files ?? []);
    input.value = '';
    const rejected: Rejection[] = [];
    const added: Attachment[] = [];
    for (const picked of files) {
      const type = fileTypeOf(picked);
      if (!type) {
        rejected.push({ name: picked.name || this.t('files.photo'), reason: 'type' });
        continue;
      }
      if (picked.size > MAX_FILE_MB * 1024 * 1024) {
        const mb = (picked.size / 1024 / 1024).toFixed(1).replace(/\.0$/, '');
        rejected.push({ name: picked.name, reason: 'size', mb });
        continue;
      }
      if (this.attachments().length + this.linked().length + added.length >= MAX_FILES) {
        rejected.push({ name: picked.name || this.t('files.photo'), reason: 'count' });
        continue;
      }
      // Phones name every camera shot alike ("image.jpg") or not at all.
      const file =
        fromCamera || !picked.name
          ? new File([picked], `${this.t('files.photo')} ${++this.photoCount}.${type.ext}`, {
              type: picked.type,
              lastModified: picked.lastModified,
            })
          : picked;
      const url = URL.createObjectURL(file);
      this.objectUrls.add(url);
      added.push({ id: this.nextId++, file, name: file.name, kind: type.kind, url });
    }
    if (added.length) this.attachments.update((list) => [...list, ...added]);
    if (rejected.length) showToast(this.snackBar, this.rejectionMessage(rejected), 6000);
    if (send && added.length) {
      this.sendText();
      return;
    }
    if (!this.voice()) this.draftInput()?.nativeElement.focus();
  }

  /**
   * Opens the file or camera picker. From the buttons below an answer that asks for a
   * document (send), what is picked goes at once, without a question of its own: it
   * answers the question before (src/backend prompts.question_for_documents).
   */
  chooseFile(input: HTMLInputElement, send = false): void {
    this.sendPicked = send;
    input.click();
  }

  /** The next files picked are sent at once (chooseFile, which sets it on every pick). */
  private sendPicked = false;

  /** The answer below which to offer sending the missing document: the latest, if it asks for one. */
  protected readonly offerDocument = computed(() => {
    const last = this.messages().at(-1);
    return last?.kind === 'ai' &&
      last.askDocument &&
      !this.answering() &&
      !this.inCall() &&
      this.rec() === 'idle'
      ? last.id
      : null;
  });

  /** Which file was refused and why; several are listed with a short reason each. */
  private rejectionMessage(rejected: Rejection[]): string {
    const params = { max: MAX_FILES, limit: MAX_FILE_MB };
    if (rejected.length === 1) {
      const [r] = rejected;
      return this.t(`files.rejected.${r.reason}` as const, {
        ...params,
        name: r.name,
        mb: r.mb ?? '',
      });
    }
    const list = rejected
      .map((r) => `${r.name} (${this.t(`files.reason.${r.reason}` as const, params)})`)
      .join(', ');
    return this.t('files.rejectedMany', { count: rejected.length, list });
  }

  /** "Aus Meine Dokumente" in the attach menu (logged in): pick stored documents. */
  pickDocument(send = false): void {
    const linked = this.linked();
    openDocumentPicker(this.bottomSheet, this.t, {
      selected: linked.map((d) => d.id),
      max: MAX_FILES - this.attachments().length,
    })
      .afterDismissed()
      .subscribe((documents) => {
        if (!documents || this.destroyed) return;
        // The picker shows what is linked already: its choice replaces it.
        this.linked.set([]);
        this.link(documents);
        if (send && this.linked().length) this.sendText();
      });
  }

  /** The stored documents go with the next question, after those linked already. */
  private link(documents: StoredRef[]): void {
    const known = new Set(this.linked().map((d) => d.id));
    const added = documents
      .filter((d) => !known.has(d.id))
      .map((d) => ({ id: d.id, filename: d.filename }));
    this.linked.update((list) => [...list, ...added]);
    // The person may still ask by voice: the input stays as it is.
    if (!this.voice()) {
      afterNextRender(() => this.draftInput()?.nativeElement.focus(), { injector: this.injector });
    }
  }

  unlink(id: number): void {
    this.linked.update((list) => list.filter((d) => d.id !== id));
  }

  removeAttachment(id: number): void {
    const gone = this.attachments().find((a) => a.id === id);
    if (gone) {
      URL.revokeObjectURL(gone.url);
      this.objectUrls.delete(gone.url);
    }
    this.attachments.update((list) => list.filter((a) => a.id !== id));
  }

  /** Accessible type name of a file chip: "PDF" or "Bild". */
  /**
   * A sent file in the chat. The browser opens it in a new tab; the iOS and Android app
   * cannot (the system has no app for a blob: link), so it shows the file in the viewer.
   */
  openFile(event: Event, a: Attachment): void {
    if (!Capacitor.isNativePlatform()) return;
    event.preventDefault();
    this.closeKeyboard();
    this.viewing.set(a);
  }

  protected fileLabel(a: Attachment): string {
    return this.t(a.kind === 'pdf' ? 'files.kind.pdf' : 'files.kind.image');
  }

  protected readonly fileAccept = FILE_ACCEPT;

  /** The first reply has been given, with its greeting. */
  private greeted = false;

  /**
   * What Salus says first, in the language of its answer (else the app's): "Grüezi! ".
   * Nothing when the answer already starts with a greeting, as the backend's fixed reply
   * to a bare "Ciao" does ("Buongiorno! Sono Salus..."), so it is not said twice.
   */
  private greeting(language?: string, answer = ''): string {
    const start = answer.trimStart().toLowerCase();
    const greets = (['de', 'fr', 'it', 'en'] as const).some((lang) => {
      const word = this.i18n.tIn(lang, 'chat.greeting').replace(/[\s!.,]+$/, '').toLowerCase();
      return word !== '' && start.startsWith(word);
    });
    return greets ? '' : `${this.i18n.tIn(language, 'chat.greeting')} `;
  }

  /**
   * The answer is written out: what belongs below it (next step, limits, sources, hotline,
   * thumbs) may show.
   */
  protected written(m: AiMessage): boolean {
    return !m.working && !m.streaming && m.shown >= m.text.length;
  }

  /** What was understood of a voice message, once: it then types itself. */
  private showTranscript(voiceId: number | undefined, transcript: string): void {
    if (voiceId === undefined || this.destroyed) return;
    this.updateMessage(voiceId, (m) =>
      m.kind === 'voice' && m.transcribing
        ? { ...m, transcribing: false, transcript, shown: 0 }
        : m,
    );
    this.ensureStream();
  }

  /**
   * The answer bubble appears at once with a general "working on it" line that changes
   * every few seconds (see WORKING). The transcript types itself as soon as the speech is
   * recognised, and the answer sentence by sentence while the backend writes it. The
   * finished answer is the valid one: where it differs from what was typed (a check
   * changed the text), it is typed again from there.
   */
  private async answer(question: Question, voiceId?: number): Promise<void> {
    this.answering.update((n) => n + 1);
    try {
      await this.answerOnce(question, voiceId);
    } finally {
      this.answering.update((n) => n - 1);
    }
  }

  private async answerOnce(question: Question, voiceId?: number): Promise<void> {
    const aiId = this.nextId++;
    this.messages.update((list) => [
      ...list,
      { kind: 'ai', id: aiId, working: true, text: '', shown: 0, hotline: false, sources: [] },
    ]);
    this.startWorking();

    // Salus greets once, at the start of its first reply: the one whose text comes first.
    let greeting: string | undefined;
    const greet = (language?: string, answer?: string) => {
      greeting ??= this.greeted ? '' : this.greeting(language, answer);
      this.greeted = true;
      return greeting;
    };
    let failed = false;
    let preview = '';
    let reply: Reply;
    try {
      reply = await this.api.ask(question, {
        transcript: (text) => this.showTranscript(voiceId, text),
        text: (piece, language) => {
          if (this.destroyed) return;
          preview += piece;
          const text = greet(language, preview) + preview;
          this.updateMessage(aiId, (m) =>
            m.kind === 'ai' ? { ...m, working: false, streaming: true, text } : m,
          );
          this.ensureStream();
        },
      });
    } catch {
      failed = true;
      reply = { transcript: '', answer: this.t('chat.error'), sources: [], offerHotline: false };
    }
    if (this.destroyed) return;
    this.showTranscript(voiceId, reply.transcript);
    // An error is not greeted: the greeting waits for the next answer that works.
    if (failed && greeting) this.greeted = false;
    const text = failed ? reply.answer : greet(reply.language, reply.answer) + reply.answer;
    this.updateMessage(aiId, (m) => ({
      kind: 'ai',
      id: aiId,
      working: false,
      text,
      // What is typed of the preview stays, as far as the answer starts the same.
      shown: m.kind === 'ai' ? Math.min(m.shown, sameStart(m.text, text)) : 0,
      hotline: reply.offerHotline,
      sources: reply.sources,
      nextStep: reply.nextStep,
      uncertainty: reply.uncertainty,
      turnId: reply.turnId,
      askDocument: reply.askDocument,
      question: reply.question,
    }));
    this.ensureStream();
  }

  /** Removes an aborted question and its pending answer from the chat. */
  private takeBack(aiId: number, voiceId: number): void {
    const voice = this.messages().find((m) => m.id === voiceId);
    if (voice?.kind === 'voice') URL.revokeObjectURL(voice.recording.url);
    this.messages.update((list) => list.filter((m) => m.id !== aiId && m.id !== voiceId));
  }

  /**
   * The caller kept speaking before the answer began: its pending answer goes, but the
   * question stays, marked as being added to. The next turn of the call (this audio and
   * the rest) takes its place, in the same bubble.
   */
  private continueTurn(aiId: number, voiceId: number): void {
    this.messages.update((list) =>
      list
        .filter((m) => m.id !== aiId)
        .map((m) => (m.id === voiceId && m.kind === 'voice' ? { ...m, continuing: true } : m)),
    );
    this.continued = voiceId;
  }

  // --- Conversation ------------------------------------------------------------

  /** Starts a hands-free call: the chat stays, the dock becomes the call bar. */
  startCall(): void {
    if (this.inCall() || this.rec() !== 'idle' || this.starting() || this.sending) return;
    this.stopPlayback();
    this.toVoice();
    this.notice.set(null);
    void this.conversation.start({
      answer: (audio, signal, sentence, retract) => this.answerTurn(audio, signal, sentence, retract),
      notice: (message) => showToast(this.snackBar, message),
    });
  }

  hangUp(): void {
    this.conversation.stop();
    // A question still waiting for the rest is never sent: it leaves the chat.
    if (this.continued !== undefined) this.takeBack(-1, this.continued);
    this.continued = undefined;
  }

  /** One turn of the call becomes a voice message, sent like a recorded one. */
  private answerTurn(
    audio: Float32Array,
    signal: AbortSignal,
    sentence: (text: string, language?: string) => void,
    retract: () => void,
  ): Promise<{ id: number; text: string } | null> {
    const blob = encodeWav(audio);
    const recording: Recording = {
      blob,
      url: URL.createObjectURL(blob),
      durationMs: (audio.length / 16000) * 1000,
      levels: loudness(audio),
    };
    const bars = toBars(recording.levels, 30, 5, 30);
    const kept = this.continued;
    this.continued = undefined;
    const previous = this.messages().find((m) => m.id === kept);
    if (previous?.kind === 'voice') {
      // The rest of a turn: the same bubble, now with the whole recording and transcript.
      URL.revokeObjectURL(previous.recording.url);
      this.updateMessage(previous.id, (m) =>
        m.kind === 'voice'
          ? { ...m, recording, bars, transcript: '', shown: 0, transcribing: true, continuing: false }
          : m,
      );
      return this.answerStreaming({ audio: blob }, previous.id, signal, sentence, retract);
    }
    const id = this.nextId++;
    this.messages.update((list) => [
      ...list,
      {
        kind: 'voice',
        id,
        recording,
        bars,
        transcript: '',
        shown: 0,
        transcribing: true,
        open: false,
        fresh: true,
        attachments: [],
      },
    ]);
    return this.answerStreaming({ audio: blob }, id, signal, sentence, retract);
  }

  /**
   * A call turn, through the same POST /ask/stream as the chat, in the short spoken format.
   * The transcript shows as soon as it is recognised; each sentence of the preview grows
   * the answer bubble and is read aloud (`sentence`) at once. The finished answer is the
   * valid one: what it adds is read too, and if a check in the backend changed what was
   * already said, Salus says so and reads the answer. Resolves with the answer; null when
   * `signal` aborted the question before anything was said (the caller kept speaking),
   * which then disappears from the chat again.
   */
  private async answerStreaming(
    question: Question,
    voiceId: number,
    signal: AbortSignal,
    sentence: (text: string, language?: string) => void,
    retract: () => void,
  ): Promise<{ id: number; text: string } | null> {
    const aiId = this.nextId++;
    this.messages.update((list) => [
      ...list,
      { kind: 'ai', id: aiId, working: true, text: '', shown: 0, hotline: false, sources: [] },
    ]);
    this.startWorking();
    // Salus greets once, at the start of its first reply, in the chat and aloud, in the
    // language of the answer; a turn taken back before anything was said leaves the
    // greeting for the next one.
    let greeting: string | undefined;
    const greetIn = (language?: string, answer?: string) =>
      (greeting ??= this.greeted ? '' : this.greeting(language, answer));
    let said = '';
    // Each sentence goes with the language of the answer: it picks the voice that reads it.
    // `greeted` = the text starts with the greeting already (the finished answer), so it
    // is not added a second time ("Buongiorno! Buongiorno!").
    const say = (text: string, language?: string, greeted = false) => {
      for (const part of sentencesOf(text)) {
        const first = said || greeted ? '' : greetIn(language, text);
        this.greeted = true;
        sentence(first + part, language);
        said = said ? `${said} ${part}` : first + part;
      }
    };
    const show = (patch: Partial<AiMessage>) => {
      this.updateMessage(aiId, (m) => (m.kind === 'ai' ? { ...m, ...patch } : m));
      this.ensureStream();
    };

    let preview = '';
    let failed = false;
    let reply: Reply;
    try {
      reply = await this.api.ask(
        question,
        {
          transcript: (text) => {
            if (!signal.aborted) this.showTranscript(voiceId, text);
          },
          text: (piece, language) => {
            if (this.destroyed) return;
            preview += piece;
            show({ working: false, streaming: true, text: greetIn(language, preview) + preview.trimStart() });
            say(piece, language);
          },
        },
        { signal, spoken: true },
      );
    } catch {
      if (signal.aborted && !said) {
        this.continueTurn(aiId, voiceId);
        return null;
      }
      failed = !preview;
      reply = {
        transcript: '',
        answer: preview || this.t('chat.error'),
        sources: [],
        offerHotline: false,
      };
      // An error is not greeted: the greeting waits for the next answer that works.
      if (!said) {
        if (failed) {
          sentence(reply.answer);
          said = reply.answer;
        } else say(reply.answer);
      }
    }
    if (this.destroyed) return null;
    if (signal.aborted && !said) {
      this.continueTurn(aiId, voiceId);
      return null;
    }
    this.showTranscript(voiceId, reply.transcript);
    const text = failed ? reply.answer : greetIn(reply.language, reply.answer) + reply.answer;
    if (!failed) this.greeted = true;
    const rest = restAfter(text, said);
    if (rest !== null) say(rest, failed ? undefined : reply.language, true);
    else {
      // The backend changed the answer after its first sentences (a second try of the
      // model, a fixed text instead of a recommendation): they are dropped unheard, since
      // the call reads an answer only once it is complete, and the valid one takes their place.
      retract();
      for (const part of sentencesOf(text)) sentence(part, failed ? undefined : reply.language);
    }
    // Its sources and turn id come with it: links below it, and it can be rated like any other.
    // The next step and the limits are shown, not read: the spoken answer is kept short.
    show({
      working: false,
      streaming: false,
      text,
      hotline: reply.offerHotline,
      sources: reply.sources,
      nextStep: reply.nextStep,
      uncertainty: reply.uncertainty,
      turnId: reply.turnId,
      askDocument: reply.askDocument,
      question: reply.question,
    });
    return { id: aiId, text };
  }

  /** The sheet asking why an answer was rated down, while it is open. */
  private ratingSheet?: MatBottomSheetRef<RatingSheet, RatingDetails>;

  /**
   * Thumbs below an answer. A rating down also asks what was wrong: the thumb is sent
   * at once, so closing the sheet loses nothing, and the reason follows if given. The
   * sheet also offers to share the question and the answer: they leave the chat with
   * the rating only when the person ticks that box.
   */
  protected rate(message: AiMessage, rating: Rating): void {
    if (message.rating !== rating) void this.sendRating(message, rating);
    if (rating === 'up' || this.ratingSheet) return;
    const sheet = openRatingSheet(this.bottomSheet, this.t, this.turnOf(message));
    this.ratingSheet = sheet;
    sheet.afterDismissed().subscribe((details) => {
      this.ratingSheet = undefined;
      if (details && !this.destroyed) void this.sendRating(message, 'down', details);
    });
  }

  /** The question an answer replies to (the transcript of a spoken one) and the answer. */
  private turnOf(answer: AiMessage): Exchange | undefined {
    const all = this.messages();
    const asked = all[all.findIndex((m) => m.id === answer.id) - 1];
    const typed =
      asked?.kind === 'voice' ? asked.transcript : asked?.kind === 'text' ? asked.text : '';
    // Documents sent alone have no text of their own: the question the backend named.
    const question = typed.trim() ? typed : (answer.question ?? '');
    return question.trim() && answer.text.trim() ? { question, answer: answer.text } : undefined;
  }

  private async sendRating(
    message: AiMessage,
    rating: Rating,
    details?: RatingDetails,
  ): Promise<void> {
    if (!message.turnId) return;
    const mark = (value?: Rating) =>
      this.updateMessage(message.id, (m) => (m.kind === 'ai' ? { ...m, rating: value } : m));
    mark(rating);
    try {
      await this.api.rate(message.turnId, rating, details);
    } catch {
      if (this.destroyed) return;
      // The thumb goes back to what it showed; a reason that failed leaves the thumb, which was sent.
      mark(details ? rating : message.rating);
      showToast(this.snackBar, this.t('chat.rate.failed'), 2600);
      return;
    }
    if (details && !this.destroyed) showToast(this.snackBar, this.t('chat.rate.thanks'));
  }

  /** Rotates the working line while any answer is being prepared. */
  private startWorking(): void {
    if (this.workTimer) return;
    this.workStep.set(0);
    this.workTimer = setInterval(() => {
      if (!this.messages().some((m) => m.kind === 'ai' && m.working)) {
        clearInterval(this.workTimer);
        this.workTimer = undefined;
        return;
      }
      this.workStep.update((step) => step + 1);
    }, WORKING_MS);
  }

  private ensureStream(): void {
    if (this.streamTimer) return;
    this.streamTimer = setInterval(() => {
      let changed = false;
      const next = this.messages().map((m) => {
        if (m.kind === 'ai' && !m.working && m.shown < m.text.length) {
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

  // --- Typing (secondary to the microphone) -----------------------------------

  /** The keyboard button: opens the text row above the microphone, or closes it. */
  toggleText(): void {
    if (this.voice()) this.toText();
    else this.toVoice();
  }

  toText(): void {
    if (this.recording() || this.inCall()) return;
    this.inputMode.set('text');
    if (this.notice() !== 'noisy') this.notice.set(null);
    // Draw the field now and focus it within the tap: iOS only opens the keyboard
    // for a focus() made while handling the user's gesture, not a frame later.
    this.cdr.detectChanges();
    this.draftInput()?.nativeElement.focus();
  }

  toVoice(): void {
    this.inputMode.set('voice');
  }

  /**
   * A tap on a button in the text row (send, +, camera, microphone) keeps the field
   * focused and the keyboard up. iOS moves the focus on the mousedown that follows a
   * tap, even when the pointerdown was prevented; a tap in the field itself goes through.
   */
  keepFieldFocus(event: MouseEvent): void {
    if (event.target !== this.draftInput()?.nativeElement) event.preventDefault();
  }

  /**
   * A tap in the chat while typing: the field lets go and the keyboard closes; the text
   * row stays. iOS does not blur a field for a tap on text or empty space by itself.
   */
  closeKeyboard(): void {
    if (this.typing()) this.draftInput()?.nativeElement.blur();
  }

  /** The attach menu closed: back into the field, the keyboard stays up. */
  refocusDraft(): void {
    afterNextRender(() => this.draftInput()?.nativeElement.focus(), {
      injector: this.injector,
    });
  }

  // --- Playback --------------------------------------------------------------

  togglePlay(id: number | 'review', recording: Recording): void {
    if (this.inCall()) return;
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
    this.reading.set(null);
  }

  /** Reads an answer aloud, or stops it. Without the TTS service only a short notice appears. */
  async toggleRead(m: AiMessage): Promise<void> {
    if (this.inCall()) return;
    if (this.reading()?.id === m.id) {
      this.stopPlayback();
      return;
    }
    this.stopPlayback();
    this.reading.set({ id: m.id, loading: true });
    let url = this.answerAudio.get(m.id);
    if (!url) {
      try {
        url = URL.createObjectURL(await this.speech.speak(m.text));
        this.answerAudio.set(m.id, url);
      } catch (error) {
        if (this.reading()?.id === m.id) this.reading.set(null);
        showToast(
          this.snackBar,
          error instanceof SpeechError ? error.message : this.t('read.unavailable'),
        );
        return;
      }
    }
    // Stopped, or another answer or recording started, while the audio was loading.
    if (this.destroyed || this.reading()?.id !== m.id) return;
    const audio = (this.audio ??= new Audio());
    audio.src = url;
    audio.onended = () => this.stopPlayback();
    void audio.play()?.catch(() => this.stopPlayback());
    this.reading.set({ id: m.id, loading: false });
  }

  // --- Navigation and housekeeping ------------------------------------------

  /** Escape, unless an overlay (the attach menu) already used it to close itself. */
  onEscape(event: Event): void {
    if (!event.defaultPrevented) this.goBack();
  }

  /** Header arrow and Escape: one step back, or leave when there is nothing to undo. */
  goBack(): void {
    if (!this.stepBack()) this.leave();
  }

  /**
   * Undoes the innermost open step. Returns false when nothing is open, so going back
   * means leaving the assistant. While a message is being sent, back waits (returns true).
   */
  stepBack(): boolean {
    if (this.ratingSheet) {
      this.ratingSheet.dismiss();
      return true;
    }
    if (this.inCall()) {
      this.hangUp();
      return true;
    }
    if (this.viewing()) {
      this.viewing.set(null);
      return true;
    }
    if (this.sending) return true;
    if (this.rec() !== 'idle' || this.starting()) {
      this.trash();
      return true;
    }
    // Text input is a step, like a call: back returns to the microphone first.
    if (!this.voice()) {
      this.toVoice();
      return true;
    }
    return false;
  }

  /** Back to the login screen: through the history if we came from there. */
  private leave(): void {
    if (this.router.lastSuccessfulNavigation()?.previousNavigation) {
      this.location.back();
    } else {
      void this.router.navigateByUrl(this.auth.loggedIn() ? '/konto' : '/', { replaceUrl: true });
    }
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    window.removeEventListener('resize', this.onResize);
    this.conversation.stop();
    this.ratingSheet?.dismiss();
    this.clearTimers();
    this.stopPlayback();
    this.audio?.removeAttribute('src');
    this.objectUrls.forEach((url) => URL.revokeObjectURL(url));
    this.answerAudio.forEach((url) => URL.revokeObjectURL(url));
  }

  protected readonly formatDuration = formatDuration;

  /** A file to send that is behind "+N" while the list is closed. */
  protected isCut(index: number): boolean {
    return !this.filesOpen() && index >= this.filesShown();
  }

  /** Lays the chips out as the list wraps them and keeps those that fit in FILE_ROWS rows. */
  private fitFiles(): void {
    const list = this.pendingList()?.nativeElement;
    if (!list) return;
    const more = list.querySelector<HTMLElement>(':scope > .file-more');
    if (more) this.moreWidth = more.getBoundingClientRect().width;
    const widths = [...list.querySelectorAll<HTMLElement>(':scope > .file-chip')].map(
      (chip) => chip.getBoundingClientRect().width,
    );
    const shown = chipsThatFit(widths, this.moreWidth, list.clientWidth, FILE_GAP, FILE_ROWS);
    if (shown !== this.filesShown()) this.filesShown.set(shown);
  }

  private updateMessage(id: number, change: (m: Message) => Message): void {
    this.messages.update((list) => list.map((m) => (m.id === id ? change(m) : m)));
  }

  private clearTimers(): void {
    clearInterval(this.streamTimer);
    this.streamTimer = undefined;
    clearInterval(this.workTimer);
    this.workTimer = undefined;
  }
}
