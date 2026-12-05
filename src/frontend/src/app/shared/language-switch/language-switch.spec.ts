import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { LanguageSwitch } from './language-switch';

describe('LanguageSwitch', () => {
  afterEach(() => localStorage.clear());

  it('shows the four languages, marks the current one and switches on a tap', () => {
    const i18n = TestBed.inject(I18n);
    i18n.lang.set('de');
    const fixture = TestBed.createComponent(LanguageSwitch);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const buttons = [...el.querySelectorAll('button')];
    expect(buttons.map((b) => b.textContent?.trim())).toEqual(['DE', 'FR', 'IT', 'EN']);
    expect(el.querySelector('[aria-pressed=true]')?.getAttribute('aria-label')).toBe('Deutsch');
    expect(el.querySelector('[role=group]')?.getAttribute('aria-label')).toBe('Sprache wählen');

    buttons[2].click();
    fixture.detectChanges();
    expect(i18n.lang()).toBe('it');
    expect(el.querySelector('[aria-pressed=true]')?.getAttribute('aria-label')).toBe('Italiano');
    expect(el.querySelector('[role=group]')?.getAttribute('aria-label')).toBe('Scegliere la lingua');
  });
});
