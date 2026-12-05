import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { LanguageSwitch } from './language-switch';

describe('LanguageSwitch', () => {
  afterEach(() => localStorage.clear());

  it('opens a list of the four languages, marks the current one and switches on a tap', async () => {
    const i18n = TestBed.inject(I18n);
    i18n.lang.set('de');
    const fixture = TestBed.createComponent(LanguageSwitch);
    fixture.detectChanges();
    const trigger = (fixture.nativeElement as HTMLElement).querySelector<HTMLButtonElement>('.trigger')!;
    expect(trigger.textContent).toContain('DE');
    expect(trigger.getAttribute('aria-label')).toBe('Sprache wählen: Deutsch');

    trigger.click();
    fixture.detectChanges();
    await fixture.whenStable();
    const items = [...document.querySelectorAll<HTMLButtonElement>('[role=menuitemradio]')];
    expect(items.map((item) => item.textContent?.trim())).toEqual([
      expect.stringContaining('Deutsch'),
      expect.stringContaining('Français'),
      expect.stringContaining('Italiano'),
      expect.stringContaining('English'),
    ]);
    expect(items[0].getAttribute('aria-checked')).toBe('true');

    items[2].click();
    fixture.detectChanges();
    expect(i18n.lang()).toBe('it');
    expect(trigger.textContent).toContain('IT');
    expect(trigger.getAttribute('aria-label')).toBe('Scegliere la lingua: Italiano');
  });
});
