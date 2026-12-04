import { inject, Injectable, InjectionToken } from '@angular/core';
import { I18n } from '../../i18n/i18n';

/** A question, typed (optionally with documents or photos) or spoken. */
export type Question = ({ text: string } | { audio: Blob }) & { files?: File[] };

/** The parts of the backend's POST /ask response the chat shows. */
export interface Reply {
  /** What was understood; for typed questions the text itself. */
  transcript: string;
  answer: string;
  /** Offer the 24/7 medical advice line below the answer. */
  offerHotline: boolean;
}

/**
 * Base URL of the voicebot API (src/backend). Empty: the same origin as the app; in
 * development `ng serve` forwards /ask to the backend (proxy.conf.json), in the
 * container nginx does (nginx.conf).
 */
export const ASSISTANT_API_URL = new InjectionToken<string>('ASSISTANT_API_URL', {
  factory: () => '',
});

/** One earlier turn, as the backend expects it in the `history` field. */
interface Turn {
  role: 'user' | 'assistant';
  text: string;
}

/** The fields of the POST /ask response used here (src/backend/schemas.py). */
interface AskResponse {
  transcript: { text: string } | null;
  answer: { text: string; type: 'answer' | 'clarify' | 'refuse' | 'refer' };
}

/** One line of POST /ask/stream (src/backend/app.py). */
type StreamEvent =
  | { type: 'transcript'; transcript: { text: string } }
  | { type: 'sentence'; text: string; language?: string }
  | { type: 'final'; response: AskResponse }
  | { type: 'error'; status: number; detail: string };

/** What askStream reports while the answer is being written. */
export interface StreamHandlers {
  /** What was understood, right after speech recognition. */
  transcript?(text: string): void;
  /**
   * Each sentence of the answer as soon as the backend has written and checked it, with
   * its language (that of the question, which may differ from the interface language).
   */
  sentence(text: string, language?: string): void;
}

/**
 * Client for the backend's POST /ask (src/backend/README.md). The backend keeps no
 * conversation, so this service sends the earlier turns with every question. Questions
 * go in the interface language. Which answers come back (demo script, Apertus or
 * Claude) is set in the backend with CSS_APP_BACKEND.
 */
@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private readonly apiUrl = inject(ASSISTANT_API_URL);
  private readonly i18n = inject(I18n);
  private sessionId = crypto.randomUUID();
  private history: Turn[] = [];

  /** Forgets the earlier turns: the next question starts a new conversation. */
  newConversation(): void {
    this.sessionId = crypto.randomUUID();
    this.history = [];
  }

  /**
   * Asks one question. Aborted through `signal` (in a call, the caller kept speaking), the
   * turn is not added to the history: the backend never sees a question without its answer.
   */
  async ask(question: Question, signal?: AbortSignal): Promise<Reply> {
    const response = await fetch(`${this.apiUrl}/ask`, {
      method: 'POST',
      body: this.form(question),
      signal,
    });
    if (!response.ok) {
      throw new Error(`POST /ask failed with ${response.status}: ${await response.text()}`);
    }
    return this.remember(question, (await response.json()) as AskResponse);
  }

  /**
   * Asks one question and reports the answer sentence by sentence while the backend
   * writes it (POST /ask/stream), so the call can speak the first sentence at once.
   * Resolves with the whole reply. A backend without the route answers through /ask:
   * the answer then comes as one sentence.
   */
  async askStream(
    question: Question,
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ): Promise<Reply> {
    const response = await fetch(`${this.apiUrl}/ask/stream`, {
      method: 'POST',
      body: this.form(question),
      signal,
    });
    if (response.status === 404 || response.status === 405) {
      const reply = await this.ask(question, signal);
      handlers.transcript?.(reply.transcript);
      handlers.sentence(reply.answer);
      return reply;
    }
    if (!response.ok || !response.body) {
      throw new Error(`POST /ask/stream failed with ${response.status}: ${await response.text()}`);
    }
    for await (const event of lines(response.body)) {
      if (event.type === 'transcript') handlers.transcript?.(event.transcript.text);
      else if (event.type === 'sentence') handlers.sentence(event.text, event.language);
      else if (event.type === 'final') return this.remember(question, event.response);
      else throw new Error(`POST /ask/stream failed with ${event.status}: ${event.detail}`);
    }
    throw new Error('POST /ask/stream ended without an answer');
  }

  private form(question: Question): FormData {
    const form = new FormData();
    form.set('language', this.i18n.lang());
    form.set('session_id', this.sessionId);
    form.set('history', JSON.stringify(this.history));
    if ('audio' in question) form.set('audio', question.audio, fileName(question.audio));
    else form.set('text', question.text);
    // The backend reads one document per question: the first attachment.
    const document = question.files?.[0];
    if (document) form.set('document', document, document.name);
    return form;
  }

  private remember(question: Question, { transcript, answer }: AskResponse): Reply {
    const asked = transcript?.text ?? ('text' in question ? question.text : '');
    this.history.push({ role: 'user', text: asked }, { role: 'assistant', text: answer.text });
    return {
      transcript: asked,
      answer: answer.text,
      // A handover (type "refer"), such as the demo's medical question, offers the hotline.
      offerHotline: answer.type === 'refer',
    };
  }
}

/** Safari records mp4, other browsers webm; a call turn is WAV (wav.ts). */
function fileName(audio: Blob): string {
  if (audio.type.includes('wav')) return 'frage.wav';
  return audio.type.includes('mp4') ? 'frage.mp4' : 'frage.webm';
}

/** The JSON objects of a stream with one per line, as they arrive. */
async function* lines(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let newline: number;
      while ((newline = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (line) yield JSON.parse(line) as StreamEvent;
      }
      if (done) break;
    }
    if (buffer.trim()) yield JSON.parse(buffer) as StreamEvent;
  } finally {
    reader.releaseLock();
  }
}
