import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';

describe('Home', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
  });

  it('greets Lea Beispiel and shows the service tiles', async () => {
    const harness = await RouterTestingHarness.create('/home');
    const el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain('Grüezi Lea Beispiel');
    expect(el.querySelectorAll('.tile').length).toBe(6);
  });

  it('tells the user that a tile is not available yet', async () => {
    const harness = await RouterTestingHarness.create('/home');
    const open = vi.spyOn(TestBed.inject(MatSnackBar), 'open');
    (harness.routeNativeElement as HTMLElement).querySelector<HTMLButtonElement>('.tile')!.click();
    expect(open).toHaveBeenCalledWith(
      'Rechnung einreichen: im Prototyp noch nicht verfügbar',
      'OK',
      { duration: 3000 },
    );
  });

  it('returns to the welcome page on logout', async () => {
    const harness = await RouterTestingHarness.create('/home');
    (harness.routeNativeElement as HTMLElement).querySelector<HTMLButtonElement>('button.logout')!.click();
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/');
  });
});
