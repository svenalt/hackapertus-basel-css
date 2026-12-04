import { inject, Injectable } from '@angular/core';
import { API_URL } from '../../shared/api-url';
import { Auth } from '../../shared/auth';

/** A question, typed or spoken. */
export type Question = { text: string } | { audio: Blob };

/** The parts of the backend's POST /ask response the chat shows. */
export interface Reply {
  /** What was understood; for typed questions the text itself. */
  transcript: string;
  answer: string;
  /** Offer the 24/7 medical advice line below the answer. */
  offerHotline: boolean;
}

/** A message of a stored chat, as GET /chats/{id}/messages returns it (src/backend/history.py). */
export interface StoredMessage {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  input_type: 'text' | 'audio' | null;
  answer: { type: 'answer' | 'clarify' | 'refuse' | 'refer' } | null;
  document: { id: number; filename: string } | null;
}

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

/**
 * Client for the backend's POST /ask (src/backend/README.md). Logged in, the backend
 * stores the chat under its id and knows the earlier turns; otherwise it keeps no
 * conversation, so this service sends the earlier turns with every question. Which
 * answers come back (demo script, Apertus or Claude) is set in the backend with
 * CSS_APP_BACKEND.
 */
@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private readonly apiUrl = inject(API_URL);
  private readonly auth = inject(Auth);
  private readonly language = 'de';
  private chatId = crypto.randomUUID();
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

  async ask(question: Question): Promise<Reply> {
    const form = new FormData();
    form.set('language', this.language);
    form.set('session_id', this.chatId);
    if (this.auth.loggedIn()) form.set('chat_id', this.chatId);
    else form.set('history', JSON.stringify(this.history));
    // Safari records mp4, other browsers webm.
    if ('audio' in question)
      form.set('audio', question.audio, question.audio.type.includes('mp4') ? 'frage.mp4' : 'frage.webm');
    else form.set('text', question.text);

    const response = await fetch(`${this.apiUrl}/ask`, {
      method: 'POST',
      body: form,
      headers: this.auth.headers(),
    });
    if (response.status === 401) this.auth.logout();
    if (!response.ok) {
      throw new Error(`POST /ask failed with ${response.status}: ${await response.text()}`);
    }
    const { transcript, answer } = (await response.json()) as AskResponse;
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
