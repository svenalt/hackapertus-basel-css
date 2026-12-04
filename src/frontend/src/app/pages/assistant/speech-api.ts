import { inject, Injectable } from '@angular/core';
import { I18n } from '../../i18n/i18n';
import { ASSISTANT_API_URL } from './assistant-api';

/** Why reading aloud failed, in words the chat can show. */
export class SpeechError extends Error {
  constructor(
    message: string,
    /** The voice is starting (endpoint scaled to zero): trying again in a minute will work. */
    readonly warmingUp = false,
  ) {
    super(message);
  }
}

/**
 * Client for the TTS service's POST /speak (src/tts/README.md): the answer as WAV, read
 * by Qwen3-TTS. Separate from /ask on purpose: when the TTS service is down, the chat
 * still works. In development `ng serve` forwards /speak to it (proxy.conf.json).
 */
@Injectable({ providedIn: 'root' })
export class SpeechApi {
  private readonly apiUrl = inject(ASSISTANT_API_URL);
  private readonly i18n = inject(I18n);

  /**
   * Reads `text` in `language` (by default the interface language). Aborted through
   * `signal`, it rejects with the AbortError (no message to show).
   */
  async speak(
    text: string,
    language: string = this.i18n.lang(),
    signal?: AbortSignal,
  ): Promise<Blob> {
    const form = new FormData();
    form.set('text', text);
    form.set('language', language);
    let response: Response;
    try {
      response = await fetch(`${this.apiUrl}/speak`, { method: 'POST', body: form, signal });
    } catch (error) {
      if (signal?.aborted) throw error;
      throw new SpeechError(this.i18n.t('read.unreachable'));
    }
    if (response.status === 503 && response.headers.has('Retry-After')) {
      throw new SpeechError(this.i18n.t('read.warming'), true);
    }
    if (!response.ok) {
      throw new SpeechError(this.i18n.t('read.unavailable'));
    }
    return response.blob();
  }
}
