import { inject, Injectable } from '@angular/core';
import { I18n } from '../../i18n/i18n';
import { API_URL } from '../../shared/api-url';
import { Auth } from '../../shared/auth';

/** A question, typed (optionally with documents or photos) or spoken. */
export type Question = ({ text: string } | { audio: Blob }) & {
  files?: File[];
  /** Logged in: one of the user's stored documents (GET /documents), instead of files. */
  documentId?: number;
};

/** A page an answer rests on, linked below it. */
export interface SourceLink {
  url: string;
  /** Who publishes the page, in the language of the answer: "Bundesamt für Gesundheit". */
  publisher: string;
  /**
   * What the page is cited for: the topic of the knowledge base entry. Only for a German
   * answer (the backend has it in German alone), and only when the page is cited for one thing.
   */
  topic: string | null;
}

/** The parts of the backend's POST /ask response the chat shows. */
export interface Reply {
  /** What was understood; for typed questions the text itself. */
  transcript: string;
  answer: string;
  /** The pages the answer rests on, each once; empty for an answer without sources. */
  sources: SourceLink[];
  /** Offer the 24/7 medical advice line below the answer. */
  offerHotline: boolean;
  /** The backend's id of this answer, to rate it. Missing when the answer did not come from the backend. */
  turnId?: string;
}

/** What the backend tells before the answer is finished (POST /ask/stream). */
export interface Progress {
  /** What was understood of a spoken question, as soon as the speech is recognised. */
  transcript?(text: string): void;
  /**
   * The next sentences of the answer while it is written, to append to those before.
   * A preview: when the answer that comes back does not start with them, a check in
   * the backend changed the text, and the answer takes their place.
   */
  text?(piece: string): void;
}

/** How a question is asked: in the hands-free conversation, or typed and recorded in the chat. */
export interface AskOptions {
  /** Ends the question (in a call, the caller kept speaking): it stays out of the history. */
  signal?: AbortSignal;
  /** The phone call: the backend writes a short answer, to be read aloud while it is written. */
  spoken?: boolean;
}

export type Rating = 'up' | 'down';

/** Why an answer was not helpful (src/backend/schemas.py RatingReason). */
export const RATING_REASONS = ['wrong', 'not_understood', 'unclear', 'no_answer', 'other'] as const;
export type RatingReason = (typeof RATING_REASONS)[number];

/** Longest comment the backend takes (src/backend/schemas.py MAX_COMMENT_CHARS). */
export const MAX_COMMENT_CHARS = 500;

/** What a person adds to a rating down; both are optional. */
export interface RatingDetails {
  reason?: RatingReason;
  comment?: string;
}

/** A message of a stored chat, as GET /chats/{id}/messages returns it (src/backend/history.py). */
export interface StoredMessage {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  input_type: 'text' | 'audio' | null;
  answer: AskResponse['answer'] | null;
  document: { id: number; filename: string } | null;
}

/** One earlier turn, as the backend expects it in the `history` field. */
interface Turn {
  role: 'user' | 'assistant';
  text: string;
}

/** The fields of the backend's response used here (src/backend/schemas.py AskResponse). */
interface AskResponse {
  turn_id: string;
  transcript: { text: string } | null;
  answer: {
    text: string;
    type: 'answer' | 'clarify' | 'refuse' | 'refer';
    language: string;
    sources?: { topic?: string | null; publisher?: string | null; url?: string | null }[];
  };
}

/** One line of the POST /ask/stream response (src/backend/schemas.py AskEvent). */
type AskEvent =
  | { event: 'transcript'; transcript: { text: string } }
  | { event: 'text'; text: string }
  | { event: 'answer'; response: AskResponse }
  | { event: 'error'; status: number; detail: string };

/** The events of a POST /ask/stream response as they arrive: one JSON object per line. */
async function* eventsOf(response: Response): AsyncGenerator<AskEvent> {
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  for (;;) {
    const { done, value } = await reader.read();
    pending += decoder.decode(value, { stream: !done });
    const lines = pending.split('\n');
    // The last piece is a line that is not all there yet, unless the response has ended.
    pending = done ? '' : lines.pop()!;
    for (const line of lines) {
      if (line.trim()) yield JSON.parse(line) as AskEvent;
    }
    if (done) return;
  }
}

/**
 * The links below an answer: one per page, since several knowledge base entries can rest
 * on the same page; such a link has no topic, as it would name only one of them. Only web
 * addresses become links; a source without one is left out.
 */
export function sourceLinks(answer: AskResponse['answer']): SourceLink[] {
  const links = new Map<string, SourceLink>();
  for (const source of answer.sources ?? []) {
    const url = source.url ?? '';
    if (!/^https?:\/\//.test(url)) continue;
    const linked = links.get(url);
    if (linked) {
      linked.topic = null;
      continue;
    }
    links.set(url, {
      url,
      publisher: source.publisher || new URL(url).hostname.replace(/^www\./, ''),
      topic: answer.language === 'de' ? (source.topic ?? null) : null,
    });
  }
  return [...links.values()];
}

/**
 * Client for the backend's POST /ask/stream (src/backend/README.md): the answer of
 * POST /ask, with the transcript and the first sentences sent ahead of it. Logged in,
 * the backend stores the chat under its id and knows the earlier turns; otherwise it
 * keeps no conversation, so this service sends the earlier turns with every question.
 * Questions go in the interface language. Which answers come back (demo script,
 * Apertus or Claude) is set in the backend with CSS_APP_BACKEND.
 */
@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private readonly apiUrl = inject(API_URL);
  private readonly auth = inject(Auth);
  private readonly i18n = inject(I18n);
  private chatId: string = crypto.randomUUID();
  private history: Turn[] = [];

  /** Forgets the earlier turns: the next question starts a new conversation. */
  newConversation(): void {
    this.chatId = crypto.randomUUID();
    this.history = [];
  }

  /** Continues a stored chat of the logged-in user and returns its messages. */
  async openChat(chatId: string): Promise<StoredMessage[]> {
    const response = await this.auth.fetch(`/chats/${encodeURIComponent(chatId)}/messages`);
    const messages = (await response.json()) as StoredMessage[];
    this.chatId = chatId;
    this.history = messages.map(({ role, text }) => ({ role, text }));
    return messages;
  }

  /**
   * The reply to a question. progress hears what is known before the reply is finished.
   * The turn goes into the history only with its answer: an aborted question never does.
   */
  async ask(question: Question, progress: Progress = {}, options: AskOptions = {}): Promise<Reply> {
    const form = new FormData();
    form.set('language', this.i18n.lang());
    form.set('session_id', this.chatId);
    if (this.auth.loggedIn()) form.set('chat_id', this.chatId);
    else form.set('history', JSON.stringify(this.history));
    if ('audio' in question) form.set('audio', question.audio, fileName(question.audio));
    else form.set('text', question.text);
    if (options.spoken) form.set('spoken', 'true');
    // The backend reads one document per question: the first attachment.
    const document = question.files?.[0];
    if (question.documentId !== undefined) form.set('document_id', String(question.documentId));
    else if (document) form.set('document', document, document.name);

    const response = await fetch(`${this.apiUrl}/ask/stream`, {
      method: 'POST',
      body: form,
      headers: this.auth.headers(),
      signal: options.signal,
    });
    if (response.status === 401) this.auth.logout();
    if (!response.ok) {
      throw new Error(`POST /ask/stream failed with ${response.status}: ${await response.text()}`);
    }
    let result: AskResponse | undefined;
    for await (const event of eventsOf(response)) {
      if (event.event === 'transcript') progress.transcript?.(event.transcript.text);
      else if (event.event === 'text') progress.text?.(event.text);
      else if (event.event === 'answer') result = event.response;
      else if (event.event === 'error') {
        // A step failed after the response had begun (speech to text, document, model).
        throw new Error(`POST /ask/stream failed with ${event.status}: ${event.detail}`);
      }
    }
    if (!result) throw new Error('POST /ask/stream ended without an answer');
    const { turn_id, transcript, answer } = result;
    const asked = transcript?.text ?? ('text' in question ? question.text : '');
    this.history.push({ role: 'user', text: asked }, { role: 'assistant', text: answer.text });
    return {
      transcript: asked,
      answer: answer.text,
      sources: sourceLinks(answer),
      // A handover (type "refer"), such as the demo's medical question, offers the hotline.
      offerHotline: answer.type === 'refer',
      turnId: turn_id,
    };
  }

  /**
   * Sends the person's rating of an answer to the backend's POST /feedback. A second
   * rating of the same answer replaces the first, so the reason can follow the thumb.
   */
  async rate(turnId: string, rating: Rating, details: RatingDetails = {}): Promise<void> {
    const response = await fetch(`${this.apiUrl}/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        turn_id: turnId,
        rating,
        reason: details.reason ?? null,
        comment: details.comment?.trim() || null,
      }),
    });
    if (!response.ok) throw new Error(`POST /feedback failed with ${response.status}`);
  }
}

/** Safari records mp4, other browsers webm; a turn of the call is WAV (wav.ts). */
function fileName(audio: Blob): string {
  if (audio.type.includes('wav')) return 'frage.wav';
  return audio.type.includes('mp4') ? 'frage.mp4' : 'frage.webm';
}
