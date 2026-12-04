import { inject, Injectable, InjectionToken } from '@angular/core';
import { I18n } from '../../i18n/i18n';

/** A question, typed (optionally with documents or photos) or spoken. */
export type Question = ({ text: string } | { audio: Blob }) & { files?: File[] };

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
  answer: {
    text: string;
    type: 'answer' | 'clarify' | 'refuse' | 'refer';
    language: string;
    sources?: { topic?: string | null; publisher?: string | null; url?: string | null }[];
  };
}

/**
 * The links below an answer: one per page, since several knowledge base entries can rest
 * on the same page; such a link has no topic, as it would name only one of them. Only web
 * addresses become links; a source without one is left out.
 */
function sourceLinks(answer: AskResponse['answer']): SourceLink[] {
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

  async ask(question: Question): Promise<Reply> {
    const form = new FormData();
    form.set('language', this.i18n.lang());
    form.set('session_id', this.sessionId);
    form.set('history', JSON.stringify(this.history));
    // Safari records mp4, other browsers webm.
    if ('audio' in question)
      form.set('audio', question.audio, question.audio.type.includes('mp4') ? 'frage.mp4' : 'frage.webm');
    else form.set('text', question.text);
    // The backend reads one document per question: the first attachment.
    const document = question.files?.[0];
    if (document) form.set('document', document, document.name);

    const response = await fetch(`${this.apiUrl}/ask`, { method: 'POST', body: form });
    if (!response.ok) {
      throw new Error(`POST /ask failed with ${response.status}: ${await response.text()}`);
    }
    const { transcript, answer } = (await response.json()) as AskResponse;
    const asked = transcript?.text ?? ('text' in question ? question.text : '');
    this.history.push({ role: 'user', text: asked }, { role: 'assistant', text: answer.text });
    return {
      transcript: asked,
      answer: answer.text,
      sources: sourceLinks(answer),
      // A handover (type "refer"), such as the demo's medical question, offers the hotline.
      offerHotline: answer.type === 'refer',
    };
  }
}
