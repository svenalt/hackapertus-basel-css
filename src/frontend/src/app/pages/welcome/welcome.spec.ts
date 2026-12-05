import { TestBed } from '@angular/core/testing';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { CHOICE_KEY, I18n } from '../../i18n/i18n';
import { HelpSheet } from '../../shared/help-sheet/help-sheet';
import { PRIVACY_URL } from './welcome';

describe('Welcome', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
    TestBed.inject(I18n).lang.set('de');
  });

  it('shows the CSS logo, the welcome title and a login button', async () => {
    const harness = await RouterTestingHarness.create('/');
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('img.logo')?.getAttribute('alt')).toBe('CSS');
    expect(el.querySelector('h1')?.textContent).toContain('Willkommen zurück');
    expect(el.querySelector('button.login')?.textContent).toContain('Login');
  });

  it('opens the login page from the login button', async () => {
    const harness = await RouterTestingHarness.create('/');
    (harness.routeNativeElement as HTMLElement)
      .querySelector<HTMLButtonElement>('button.login')!
      .click();
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/login');
  });

  it('goes straight to the account when already logged in', async () => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: { id: 1 } }));
    const harness = await RouterTestingHarness.create('/');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    (harness.routeNativeElement as HTMLElement)
      .querySelector<HTMLButtonElement>('button.login')!
      .click();
    expect(navigate).toHaveBeenCalledWith('/konto');
    localStorage.clear();
  });

  it('links the privacy statement in German, in English for the other languages', async () => {
    const harness = await RouterTestingHarness.create('/');
    const el = harness.routeNativeElement as HTMLElement;
    const hrefs = () => [...el.querySelectorAll('.legal a')].map((a) => a.getAttribute('href'));
    expect(hrefs()).toEqual([PRIVACY_URL.de, PRIVACY_URL.de]);

    TestBed.inject(I18n).lang.set('fr');
    harness.fixture.detectChanges();
    expect(hrefs()).toEqual([PRIVACY_URL.other, PRIVACY_URL.other]);
  });

  it('links to the registration', async () => {
    const harness = await RouterTestingHarness.create('/');
    const link = (harness.routeNativeElement as HTMLElement).querySelector('a.link');
    expect(link?.getAttribute('href')).toBe('/registrieren');
  });

  it('switches the interface language from the language select next to the help button', async () => {
    const harness = await RouterTestingHarness.create('/');
    await harness.fixture.whenStable();
    harness.fixture.detectChanges();
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('.top mat-select.language')?.textContent).toContain('DE');

    el.querySelector<HTMLElement>('mat-select.language .mat-mdc-select-trigger')!.click();
    harness.fixture.detectChanges();
    const options = [...document.querySelectorAll<HTMLElement>('mat-option')];
    expect(options.map((o) => o.textContent?.trim())).toEqual(['Deutsch', 'Français', 'Italiano', 'English']);
    options[1].click();
    harness.fixture.detectChanges();

    expect(TestBed.inject(I18n).lang()).toBe('fr');
    expect(localStorage.getItem(CHOICE_KEY)).toBe('fr');
    expect(el.querySelector('h1')?.textContent).toContain('Bienvenue');
    localStorage.removeItem(CHOICE_KEY);
  });

  it('opens the help sheet from the help button', async () => {
    const harness = await RouterTestingHarness.create('/');
    const open = vi.spyOn(TestBed.inject(MatBottomSheet), 'open');
    (harness.routeNativeElement as HTMLElement)
      .querySelector<HTMLButtonElement>('button.help')!
      .click();
    expect(open).toHaveBeenCalledWith(
      HelpSheet,
      expect.objectContaining({ panelClass: 'ka-sheet-panel' }),
    );
  });
});
