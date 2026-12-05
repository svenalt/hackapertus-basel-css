import { DestroyRef, DOCUMENT, effect, inject, Injectable, linkedSignal, signal } from '@angular/core';
import { API_URL } from '../shared/api-url';
import { de, Messages } from './messages/de';
import { en } from './messages/en';
import { fr } from './messages/fr';
import { it } from './messages/it';

export const LANGS = ['de', 'fr', 'it', 'en'] as const;
export type Lang = (typeof LANGS)[number];
/** Each language in its own name, as language pickers show them. */
export const LANGUAGE_NAMES: Record<Lang, string> = { de: 'Deutsch', fr: 'Français', it: 'Italiano', en: 'English' };
export type MessageKey = keyof Messages;

const MESSAGES: Record<Lang, Messages> = { de, en, fr, it };

/**
 * The interface language: German, French, Italian or English.
 *
 * After login, the user's preferred language decides (set at registration, changed in
 * the settings); it switches at once when the user changes it. Before login and after
 * logout, the language picked with the drop-down on the welcome page (pick, kept on the
 * device) decides; without one, UI_LANGUAGE in .env (the backend passes it on in
 * GET /config, read once at the start); unset too, the phone's language settings: the
 * first language in the device's list that the app has (navigator.languages; Swiss
 * German counts as German), else German; a change in the settings while the app is
 * open applies at once. Templates call t('key'); it reads
 * the language signal, so they update on a switch.
 */
@Injectable({ providedIn: 'root' })
export class I18n {
  private readonly document = inject(DOCUMENT);
  private readonly apiUrl = inject(API_URL);
  /** The language of the phone (or browser) settings. */
  private readonly device = signal<Lang>(deviceLang());
  /** The logged-in user's preferred language; null when logged out. Auth keeps it. */
  private readonly account = signal<Lang | null>(null);
  /** The language picked with the drop-down before login (pick), kept on this device. */
  private readonly picked = signal<Lang | null>(storedPick());
  /** The language UI_LANGUAGE sets; null when unset. */
  private readonly configured = signal<Lang | null>(null);
  /**
   * The account's language when logged in, else the one picked on this device, else
   * UI_LANGUAGE, else the phone's. Settable, until one of them changes.
   */
  readonly lang = linkedSignal<Lang>(
    () => this.account() ?? this.picked() ?? this.configured() ?? this.device(),
  );

  constructor() {
    effect(() => {
      this.document.documentElement.lang = this.lang();
    });
    // Fired when the language in the phone (or browser) settings changes.
    const view = this.document.defaultView;
    const follow = () => this.device.set(deviceLang());
    view?.addEventListener('languagechange', follow);
    inject(DestroyRef).onDestroy(() => view?.removeEventListener('languagechange', follow));
  }

  /** The language picked with the drop-down before login; kept on this device. */
  pick(lang: Lang): void {
    this.picked.set(lang);
    try {
      localStorage.setItem(PICKED_KEY, lang);
    } catch {
      // Storage blocked: the choice holds until the app is closed.
    }
  }

  /** Called by Auth on login, logout and a change in the settings. */
  setAccountLanguage(lang: string | null | undefined): void {
    this.account.set(isLang(lang) ? lang : null);
  }

  /**
   * Takes the language UI_LANGUAGE sets from the backend (GET /config). Without one,
   * or when the backend does not answer within two seconds, the account's or the
   * device's language stays.
   */
  async loadConfigured(): Promise<void> {
    try {
      const response = await fetch(`${this.apiUrl}/config`, { signal: AbortSignal.timeout(2000) });
      if (!response.ok) return;
      const { ui_language } = (await response.json()) as { ui_language?: string | null };
      if (!isLang(ui_language)) return;
      this.configured.set(ui_language);
    } catch {
      // Backend not reachable or an old one without /config: the account's or the device's language stays.
    }
  }

  /** The message for key in the current language; {name} placeholders are filled from params. */
  readonly t = (key: MessageKey, params?: Record<string, string | number>): string => {
    const text = MESSAGES[this.lang()][key];
    return params
      ? text.replace(/\{(\w+)\}/g, (match, name: string) => `${params[name] ?? match}`)
      : text;
  };

  /** The message for key in another language, such as the one an answer is written in; the current one if the app has no such language. */
  readonly tIn = (lang: string | null | undefined, key: MessageKey): string =>
    MESSAGES[isLang(lang) ? lang : this.lang()][key];
}

const PICKED_KEY = 'css.lang';

function storedPick(): Lang | null {
  try {
    const value = localStorage.getItem(PICKED_KEY);
    return isLang(value) ? value : null;
  } catch {
    return null;
  }
}

const isLang = (value: string | null | undefined): value is Lang => LANGS.includes(value as Lang);

/** The first of the device's preferred languages the app supports, else German. */
export function deviceLang(languages = globalThis.navigator?.languages ?? []): Lang {
  for (const tag of languages) {
    const base = tag.split('-')[0].toLowerCase();
    const lang = base === 'gsw' ? 'de' : base;
    if (isLang(lang)) return lang;
  }
  return 'de';
}
