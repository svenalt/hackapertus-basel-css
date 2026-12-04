import { inject, Injectable } from '@angular/core';
import { I18n, Lang } from '../../i18n/i18n';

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
 * Demo reply, until the frontend calls the backend's POST /ask (src/backend/README.md):
 * every question, typed or spoken, gets the same example answer. Answers come in the
 * interface language; the backend call should send it along.
 */
@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private readonly i18n = inject(I18n);

  async ask(question: Question): Promise<Reply> {
    await new Promise((resolve) => setTimeout(resolve, 'audio' in question ? 3000 : 2400));
    const transcript = 'text' in question ? question.text : '';
    return { transcript, answer: EXAMPLE_REPLY[this.i18n.lang()], offerHotline: false };
  }
}

const EXAMPLE_REPLY: Record<Lang, string> = {
  de:
    'Ich bin Salus, die Göttin der Gesundheit, der Sicherheit und des Wohlergehens. Der ' +
    'Schweizer Gruss «Salü» kommt vom französischen salut, und dieses vom lateinischen salus.',
  fr:
    'Je suis Salus, déesse de la santé, de la sécurité et du bien-être. Le salut suisse ' +
    'alémanique « Salü » vient du français salut, qui vient lui-même du latin salus.',
  en:
    'I’m Salus; Goddess of health, safety and wellbeing. The Swiss German greeting “Salü” ' +
    'comes from French salut, which comes from Latin salus.',
};
