import { TestBed } from '@angular/core/testing';
import { Auth } from '../shared/auth';
import { CHOICE_KEY, deviceLang, I18n } from './i18n';
import { de } from './messages/de';
import { en } from './messages/en';
import { fr } from './messages/fr';
import { it as italian } from './messages/it';

describe('I18n', () => {
  it('has every message in all four languages', () => {
    const keys = Object.keys(de).sort();
    expect(Object.keys(fr).sort()).toEqual(keys);
    expect(Object.keys(italian).sort()).toEqual(keys);
    expect(Object.keys(en).sort()).toEqual(keys);
    for (const messages of [de, fr, italian, en]) {
      for (const text of Object.values(messages)) expect(text.trim()).not.toBe('');
    }
  });

  it('translates in the current language and fills placeholders', () => {
    const i18n = TestBed.inject(I18n);
    i18n.lang.set('de');
    expect(i18n.t('files.remove', { name: 'a.pdf' })).toBe('a.pdf entfernen');
    i18n.lang.set('fr');
    expect(i18n.t('files.remove', { name: 'a.pdf' })).toBe('Retirer a.pdf');
    i18n.lang.set('it');
    expect(i18n.t('files.remove', { name: 'a.pdf' })).toBe('Rimuovere a.pdf');
    i18n.lang.set('en');
    expect(i18n.t('welcome.title')).toBe('Welcome back');
  });

  it('takes the first supported language from the phone settings', () => {
    expect(deviceLang(['fr-CH', 'de-CH'])).toBe('fr');
    expect(deviceLang(['it-CH', 'en-GB', 'de'])).toBe('it');
    expect(deviceLang(['rm-CH', 'en-GB', 'de'])).toBe('en');
    expect(deviceLang(['gsw-CH'])).toBe('de');
    expect(deviceLang(['it-IT'])).toBe('it');
    expect(deviceLang(['rm-CH'])).toBe('de');
    expect(deviceLang([])).toBe('de');
  });

  it('follows a change of the phone language', () => {
    const languages = vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US']);
    const i18n = TestBed.inject(I18n);
    expect(i18n.lang()).toBe('en');

    languages.mockReturnValue(['fr-CH']);
    window.dispatchEvent(new Event('languagechange'));
    expect(i18n.lang()).toBe('fr');

    TestBed.tick();
    expect(document.documentElement.lang).toBe('fr');
  });

  it('keeps the language chosen on the first screen while logged out, the account\'s when logged in', () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
    try {
      const i18n = TestBed.inject(I18n);
      i18n.choose('fr');
      expect(i18n.lang()).toBe('fr');
      expect(localStorage.getItem(CHOICE_KEY)).toBe('fr');

      i18n.setAccountLanguage('it');
      expect(i18n.lang()).toBe('it');
      i18n.setAccountLanguage(null);
      expect(i18n.lang()).toBe('fr');

      window.dispatchEvent(new Event('languagechange'));
      expect(i18n.lang()).toBe('fr');
    } finally {
      localStorage.removeItem(CHOICE_KEY);
    }
  });

  it('starts in the language chosen before a reload', () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
    localStorage.setItem(CHOICE_KEY, 'en');
    try {
      expect(TestBed.inject(I18n).lang()).toBe('en');
    } finally {
      localStorage.removeItem(CHOICE_KEY);
    }
  });

  it('uses the preferred language of the logged-in user, the phone language after logout', () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
    localStorage.setItem(
      'css.auth',
      JSON.stringify({
        token: 't',
        user: {
          id: 5,
          first_name: 'Daniele',
          last_name: 'Daniele',
          email: 'daniele@example.ch',
          insurance_number: '5555',
          preferred_language: 'it',
        },
      }),
    );
    try {
      const auth = TestBed.inject(Auth);
      const i18n = TestBed.inject(I18n);
      expect(i18n.lang()).toBe('it');
      expect(i18n.t('welcome.title')).toBe(italian['welcome.title']);

      window.dispatchEvent(new Event('languagechange'));
      expect(i18n.lang()).toBe('it');

      auth.logout();
      expect(i18n.lang()).toBe('de');
    } finally {
      localStorage.removeItem('css.auth');
    }
  });

  describe('with UI_LANGUAGE from the backend', () => {
    afterEach(() => {
      vi.unstubAllGlobals();
      vi.restoreAllMocks();
    });

    const config = (body: unknown, status = 200) =>
      vi.fn(async () => new Response(JSON.stringify(body), { status }));

    it('takes the configured language and keeps it when the phone language changes', async () => {
      const languages = vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
      const fetchMock = config({ ui_language: 'it' });
      vi.stubGlobal('fetch', fetchMock);
      const i18n = TestBed.inject(I18n);

      await i18n.loadConfigured();
      expect(fetchMock).toHaveBeenCalledWith('/config', expect.anything());
      expect(i18n.lang()).toBe('it');

      languages.mockReturnValue(['fr-CH']);
      window.dispatchEvent(new Event('languagechange'));
      expect(i18n.lang()).toBe('it');
    });

    it('gives way to the preferred language of the logged-in user', async () => {
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
      vi.stubGlobal('fetch', config({ ui_language: 'fr' }));
      const i18n = TestBed.inject(I18n);
      await i18n.loadConfigured();
      expect(i18n.lang()).toBe('fr');

      i18n.setAccountLanguage('it');
      expect(i18n.lang()).toBe('it');
      i18n.setAccountLanguage(null);
      expect(i18n.lang()).toBe('fr');
    });

    it('gives way to the language chosen on the first screen', async () => {
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-CH']);
      vi.stubGlobal('fetch', config({ ui_language: 'fr' }));
      const i18n = TestBed.inject(I18n);
      await i18n.loadConfigured();
      i18n.choose('en');
      expect(i18n.lang()).toBe('en');
      localStorage.removeItem(CHOICE_KEY);
    });

    it('keeps the device language without one, or without an answer', async () => {
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['fr-CH']);
      const i18n = TestBed.inject(I18n);

      vi.stubGlobal('fetch', config({ ui_language: null }));
      await i18n.loadConfigured();
      expect(i18n.lang()).toBe('fr');

      vi.stubGlobal('fetch', config({ detail: 'Not Found' }, 404));
      await i18n.loadConfigured();
      expect(i18n.lang()).toBe('fr');

      vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))));
      await i18n.loadConfigured();
      expect(i18n.lang()).toBe('fr');
    });
  });
});
