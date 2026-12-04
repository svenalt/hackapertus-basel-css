import { Injectable } from '@angular/core';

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

/**
 * Demo answers from the design prototype, until the frontend calls the backend's
 * POST /ask (src/backend/README.md). Spoken questions get the script in order.
 */
@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private next = 0;

  async ask(question: Question): Promise<Reply> {
    await new Promise((resolve) => setTimeout(resolve, 'audio' in question ? 1300 : 1400));
    if ('text' in question) {
      const match = DEMO_SCRIPT.find(
        (item) => item.q.toLowerCase() === question.text.toLowerCase(),
      );
      return match
        ? { transcript: question.text, answer: match.a, offerHotline: !!match.hotline }
        : { transcript: question.text, answer: FALLBACK_ANSWER, offerHotline: false };
    }
    const item = DEMO_SCRIPT[this.next++ % DEMO_SCRIPT.length];
    return { transcript: item.q, answer: item.a, offerHotline: !!item.hotline };
  }
}

const DEMO_SCRIPT: { q: string; a: string; hotline?: boolean }[] = [
  {
    q: 'Ich habe seit gestern Halsschmerzen und leichtes Fieber. Was kann ich selbst tun?',
    a:
      'Das klingt nach einem typischen Infekt der oberen Atemwege. Was oft hilft:\n' +
      '• viel trinken, zum Beispiel warmen Tee\n' +
      '• Ruhe und genügend Schlaf\n' +
      '• Lutschtabletten gegen das Kratzen im Hals\n\n' +
      'Lassen Sie sich ärztlich beraten, wenn das Fieber länger als drei Tage dauert, über 39 °C ' +
      'steigt oder Sie Mühe beim Atmen oder Schlucken haben.',
    hotline: true,
  },
  {
    q: 'Darf ich dazu Ibuprofen nehmen?',
    a:
      'Für viele Erwachsene ist Ibuprofen bei Fieber und Schmerzen geeignet. Halten Sie sich an ' +
      'die Dosierung in der Packungsbeilage. Bei Magenproblemen, Asthma, in der Schwangerschaft ' +
      'oder wenn Sie weitere Medikamente nehmen, fragen Sie vorher in der Apotheke nach.',
  },
  {
    q: 'Wie lange bin ich ansteckend?',
    a:
      'Bei einer gewöhnlichen Erkältung sind Sie in den ersten Tagen am ansteckendsten. ' +
      'Häufiges Händewaschen und Abstand zu Risikopersonen helfen, andere zu schützen.',
  },
];

const FALLBACK_ANSWER =
  'Danke für Ihre Frage. In diesem Prototyp steht hier eine Beispielantwort. Im fertigen ' +
  'Assistenten erscheint an dieser Stelle die Antwort auf Ihre Frage.';
