import { TestBed } from '@angular/core/testing';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { ContactSheet } from '../../shared/contact-sheet/contact-sheet';

describe('Welcome', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
  });

  it('shows the welcome title and a login button', async () => {
    const harness = await RouterTestingHarness.create('/');
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain('Willkommen zurück');
    expect(el.querySelector('button.login')?.textContent).toContain('Login');
  });

  it('goes to the home page when Login is clicked, without credentials', async () => {
    const harness = await RouterTestingHarness.create('/');
    (harness.routeNativeElement as HTMLElement).querySelector<HTMLButtonElement>('button.login')!.click();
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/home');
  });

  it('opens the contact sheet from the help button', async () => {
    const harness = await RouterTestingHarness.create('/');
    const open = vi.spyOn(TestBed.inject(MatBottomSheet), 'open');
    (harness.routeNativeElement as HTMLElement).querySelector<HTMLButtonElement>('button.help')!.click();
    expect(open).toHaveBeenCalledWith(ContactSheet);
  });
});
