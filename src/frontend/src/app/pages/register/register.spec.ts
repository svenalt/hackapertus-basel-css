import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { ApiError, Auth } from '../../shared/auth';

function fill(el: HTMLElement, name: string, value: string) {
  const input = el.querySelector<HTMLInputElement>(`input[formcontrolname="${name}"]`)!;
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

describe('Register', () => {
  let register: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
    register = vi.spyOn(TestBed.inject(Auth), 'register') as unknown as ReturnType<typeof vi.fn>;
  });

  async function submit(harness: RouterTestingHarness, repeat = 'geheim-123') {
    const el = harness.routeNativeElement as HTMLElement;
    fill(el, 'firstName', 'Anna');
    fill(el, 'lastName', 'Demo');
    fill(el, 'email', 'anna@example.ch');
    fill(el, 'insuranceNumber', '123.456.789');
    fill(el, 'password', 'geheim-123');
    fill(el, 'repeat', repeat);
    el.querySelector<HTMLButtonElement>('button[type="submit"]')!.click();
    await harness.fixture.whenStable();
    harness.detectChanges();
    return el;
  }

  it('has no language field and sends the interface language', async () => {
    TestBed.inject(I18n).lang.set('it');
    register.mockResolvedValue(undefined);
    const harness = await RouterTestingHarness.create('/registrieren');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    const el = await submit(harness);
    expect(el.querySelector('mat-select')).toBeNull();
    expect(register).toHaveBeenCalledWith({
      insurance_number: '123.456.789',
      first_name: 'Anna',
      last_name: 'Demo',
      email: 'anna@example.ch',
      preferred_language: 'it',
      password: 'geheim-123',
    });
    expect(navigate).toHaveBeenCalledWith('/konto', { replaceUrl: true });
  });

  it('says under the form which language the account gets', async () => {
    TestBed.inject(I18n).lang.set('it');
    const harness = await RouterTestingHarness.create('/registrieren');
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('form ~ .language')?.textContent).toContain(
      'La vostra lingua preferita: Italiano.',
    );
  });

  it('does not send different passwords', async () => {
    TestBed.inject(I18n).lang.set('de');
    const harness = await RouterTestingHarness.create('/registrieren');
    const el = await submit(harness, 'anderes-passwort');
    expect(register).not.toHaveBeenCalled();
    expect(el.textContent).toContain('Die Passwörter stimmen nicht überein.');
  });

  it('says when the insurance number or email is taken', async () => {
    TestBed.inject(I18n).lang.set('de');
    register.mockRejectedValue(new ApiError(409, 'insurance number or email already registered'));
    const harness = await RouterTestingHarness.create('/registrieren');
    const el = await submit(harness);
    expect(el.querySelector('.error')?.textContent).toContain('gibt es schon ein Konto');
  });
});
