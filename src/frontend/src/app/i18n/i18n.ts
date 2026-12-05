import { DestroyRef, DOCUMENT, effect, inject, Injectable, signal } from '@angular/core';
import { API_URL } from '../shared/api-url';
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
 * Before login, the language picked with the language drop-down on the welcome page
 * (pick, kept on the device) decides. Without one, UI_LANGUAGE in .env sets it (the
 * backend passes it on in GET /config, read once at the start). Unset too, the phone's
 * language settings decide: the first language in the device's list that the app has
 * (navigator.languages; Swiss German counts as German), else German; a change in the
 * settings while the app is open applies at once. Once logged in, the language the user chose (registration,
 * Settings) applies instead (Auth calls choose); after logout the one before login
 * again. Templates call t('key'); it reads the language signal, so they update on a
 * switch.
 */
@Injectable({ providedIn: 'root' })
export class I18n {
  private readonly document = inject(DOCUMENT);
  private readonly apiUrl = inject(API_URL);
  /** The language picked on this device before login (pick), if any. */
  private picked: Lang | null = storedPick();
  readonly lang = signal<Lang>(this.picked ?? deviceLang());
  /** The language UI_LANGUAGE sets; null while the device's language decides. */
  private configured: Lang | null = null;
  /** The logged-in user's language, before UI_LANGUAGE and the device's settings. */
  private chosen: Lang | null = null;

  constructor() {
    effect(() => {
      this.document.documentElement.lang = this.lang();
    });
    // Fired when the language in the phone (or browser) settings changes.
    const view = this.document.defaultView;
    const follow = () => {
      if (!this.chosen) this.lang.set(this.beforeLogin());
    };
    view?.addEventListener('languagechange', follow);
    inject(DestroyRef).onDestroy(() => view?.removeEventListener('languagechange', follow));
  }

  /** The user's language after login, or null after logout: back to the one before login. */
  choose(lang: string | null | undefined): void {
    const next = isLang(lang) ? lang : null;
    if (next) this.lang.set(next);
    else if (this.chosen) this.lang.set(this.beforeLogin());
    this.chosen = next;
  }

  /** The language picked with the switch before login; kept on this device, it wins over UI_LANGUAGE. */
  pick(lang: Lang): void {
    this.picked = lang;
    try {
      localStorage.setItem(PICKED_KEY, lang);
    } catch {
      // Storage blocked: the choice holds until the app is closed.
    }
    if (!this.chosen) this.lang.set(lang);
  }

  /** Before login and after logout: the language picked here, else UI_LANGUAGE, else the device's. */
  private beforeLogin(): Lang {
    return this.picked ?? this.configured ?? deviceLang();
  }

  /**
   * Takes the language UI_LANGUAGE sets from the backend (GET /config). Without one,
   * or when the backend does not answer within two seconds, the device's language stays.
   * A logged-in user's language stays too.
   */
  async loadConfigured(): Promise<void> {
    try {
      const response = await fetch(`${this.apiUrl}/config`, { signal: AbortSignal.timeout(2000) });
      if (!response.ok) return;
      const { ui_language } = (await response.json()) as { ui_language?: string | null };
      if (!isLang(ui_language)) return;
      this.configured = ui_language;
      if (!this.chosen) this.lang.set(this.beforeLogin());
    } catch {
      // Backend not reachable or an old one without /config: the device's language stays.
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
