import { DestroyRef, DOCUMENT, effect, inject, Injectable, linkedSignal, signal } from '@angular/core';
import { de, Messages } from './messages/de';
import { en } from './messages/en';
import { fr } from './messages/fr';
import { it } from './messages/it';

export const LANGS = ['de', 'fr', 'it', 'en'] as const;
export type Lang = (typeof LANGS)[number];
export type MessageKey = keyof Messages;

const MESSAGES: Record<Lang, Messages> = { de, en, fr, it };

/**
 * The interface language: German, French, Italian or English.
 *
 * After login, the user's preferred language decides (set at registration, changed in
 * the settings); it switches at once when the user changes it, and back to the phone's
 * language on logout. Before login, the phone's language settings decide: the first
 * language in the device's list that the app has (navigator.languages; Swiss German
 * counts as German), else German; a change in the settings while the app is open
 * applies at once. Templates call t('key'); it reads the language signal, so they
 * update on a switch.
 */
@Injectable({ providedIn: 'root' })
export class I18n {
  private readonly document = inject(DOCUMENT);
  /** The language of the phone (or browser) settings. */
  private readonly device = signal<Lang>(deviceLang());
  /** The logged-in user's preferred language; null when logged out. Auth keeps it. */
  private readonly account = signal<Lang | null>(null);
  /** The account's language when logged in, else the phone's. Settable, until either changes. */
  readonly lang = linkedSignal<Lang>(() => this.account() ?? this.device());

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

  /** Called by Auth on login, logout and a change in the settings. */
  setAccountLanguage(lang: string | null | undefined): void {
    this.account.set(isLang(lang) ? lang : null);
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
