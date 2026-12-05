import { DestroyRef, DOCUMENT, effect, inject, Injectable, signal } from '@angular/core';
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
 * Before login, the phone's language settings decide: the first language in the
 * device's list that the app has (navigator.languages; Swiss German counts as German),
 * else German; a change in the settings while the app is open applies at once. Once
 * logged in, the language the user chose (registration, Settings) applies instead
 * (Auth calls choose); after logout the device's again. Templates call t('key'); it reads the language signal, so they
 * update on a switch.
 */
@Injectable({ providedIn: 'root' })
export class I18n {
  private readonly document = inject(DOCUMENT);
  readonly lang = signal<Lang>(deviceLang());
  /** The logged-in user's language, which the device's settings do not change. */
  private chosen: Lang | null = null;

  constructor() {
    effect(() => {
      this.document.documentElement.lang = this.lang();
    });
    // Fired when the language in the phone (or browser) settings changes.
    const view = this.document.defaultView;
    const follow = () => {
      if (!this.chosen) this.lang.set(deviceLang());
    };
    view?.addEventListener('languagechange', follow);
    inject(DestroyRef).onDestroy(() => view?.removeEventListener('languagechange', follow));
  }

  /** The user's language after login, or null after logout: back to the device's. */
  choose(lang: string | null | undefined): void {
    const next = isLang(lang) ? lang : null;
    if (next) this.lang.set(next);
    else if (this.chosen) this.lang.set(deviceLang());
    this.chosen = next;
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
