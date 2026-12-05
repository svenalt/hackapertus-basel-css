import { TestBed } from '@angular/core/testing';
import { Auth } from '../shared/auth';
import { deviceLang, I18n } from './i18n';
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
});
