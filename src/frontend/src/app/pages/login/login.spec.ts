import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { ApiError, Auth } from '../../shared/auth';

/** Types into the field with this form control name. */
function fill(el: HTMLElement, name: string, value: string) {
  const input = el.querySelector<HTMLInputElement>(`input[formcontrolname="${name}"]`)!;
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

describe('Login', () => {
  let login: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
    TestBed.inject(I18n).lang.set('de');
    login = vi.spyOn(TestBed.inject(Auth), 'login') as unknown as ReturnType<typeof vi.fn>;
  });

  async function submit(harness: RouterTestingHarness) {
    const el = harness.routeNativeElement as HTMLElement;
    fill(el, 'insuranceNumber', '123.456.789');
    fill(el, 'password', 'geheim-123');
    el.querySelector<HTMLButtonElement>('button[type="submit"]')!.click();
    await harness.fixture.whenStable();
    harness.detectChanges();
    return el;
  }

  it('changes the language of the page with the switch before login', async () => {
    const harness = await RouterTestingHarness.create('/login');
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain('Login');
    el.querySelector<HTMLButtonElement>('app-language-switch .trigger')!.click();
    harness.detectChanges();
    await harness.fixture.whenStable();
    document.querySelector<HTMLButtonElement>('[role=menuitemradio][lang=fr]')!.click();
    harness.detectChanges();
    expect(el.querySelector('.lead')?.textContent).toContain('numéro');
  });

  it('logs in and opens the account', async () => {
    login.mockResolvedValue(undefined);
    const harness = await RouterTestingHarness.create('/login');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    await submit(harness);
    expect(login).toHaveBeenCalledWith('123.456.789', 'geheim-123');
    expect(navigate).toHaveBeenCalledWith('/konto', { replaceUrl: true });
  });

  it('opens the page that asked for the login', async () => {
    login.mockResolvedValue(undefined);
    const harness = await RouterTestingHarness.create('/login?weiter=%2Fdokumente');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    await submit(harness);
    expect(navigate).toHaveBeenCalledWith('/dokumente', { replaceUrl: true });
  });

  it('never goes to another site after login', async () => {
    login.mockResolvedValue(undefined);
    const harness = await RouterTestingHarness.create('/login?weiter=%2F%2Fevil.example');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    await submit(harness);
    expect(navigate).toHaveBeenCalledWith('/konto', { replaceUrl: true });
  });

  it('says when insurance number or password is wrong', async () => {
    login.mockRejectedValue(new ApiError(401, 'wrong insurance number or password'));
    const harness = await RouterTestingHarness.create('/login');
    const el = await submit(harness);
    expect(el.querySelector('.error')?.textContent).toContain(
      'Versicherten-Nummer oder Passwort ist falsch.',
    );
  });

  it('follows the interface language', async () => {
    TestBed.inject(I18n).lang.set('it');
    const harness = await RouterTestingHarness.create('/login');
    expect((harness.routeNativeElement as HTMLElement).querySelector('h1')?.textContent).toContain(
      'Login',
    );
    expect((harness.routeNativeElement as HTMLElement).textContent).toContain(
      'Numero d’assicurato',
    );
  });
});
