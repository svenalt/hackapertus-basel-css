import { TestBed } from '@angular/core/testing';
import { deviceLang, I18n } from './i18n';
import { de } from './messages/de';
import { en } from './messages/en';
import { fr } from './messages/fr';

describe('I18n', () => {
  it('has every message in all three languages', () => {
    const keys = Object.keys(de).sort();
    expect(Object.keys(fr).sort()).toEqual(keys);
    expect(Object.keys(en).sort()).toEqual(keys);
    for (const messages of [de, fr, en]) {
      for (const text of Object.values(messages)) expect(text.trim()).not.toBe('');
    }
  });

  it('translates in the current language and fills placeholders', () => {
    const i18n = TestBed.inject(I18n);
    i18n.lang.set('de');
    expect(i18n.t('files.remove', { name: 'a.pdf' })).toBe('a.pdf entfernen');
    i18n.lang.set('fr');
    expect(i18n.t('files.remove', { name: 'a.pdf' })).toBe('Retirer a.pdf');
    i18n.lang.set('en');
    expect(i18n.t('welcome.title')).toBe('Welcome back');
  });

  it('takes the first supported language from the phone settings', () => {
    expect(deviceLang(['fr-CH', 'de-CH'])).toBe('fr');
    expect(deviceLang(['it-CH', 'en-GB', 'de'])).toBe('en');
    expect(deviceLang(['gsw-CH'])).toBe('de');
    expect(deviceLang(['it-IT'])).toBe('de');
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
});
