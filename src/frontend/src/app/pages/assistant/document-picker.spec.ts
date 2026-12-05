import { TestBed } from '@angular/core/testing';
import { MAT_BOTTOM_SHEET_DATA, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { I18n } from '../../i18n/i18n';
import { DocumentPicker } from './document-picker';

const DOCUMENTS = [8, 7, 6].map((id) => ({
  id,
  origin: 'insurer',
  filename: `abrechnung-${id}.pdf`,
  content_type: 'application/pdf',
  size_bytes: 2048,
  chat_id: null,
  chat_title: null,
  created_at: '2026-11-20T08:00:00Z',
}));

describe('DocumentPicker', () => {
  let dismiss: ReturnType<typeof vi.fn>;

  async function open(selected: number[], max: number) {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: { id: 1 } }));
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(DOCUMENTS))));
    dismiss = vi.fn();
    TestBed.configureTestingModule({
      providers: [
        { provide: MatBottomSheetRef, useValue: { dismiss } },
        { provide: MAT_BOTTOM_SHEET_DATA, useValue: { selected, max } },
      ],
    });
    TestBed.inject(I18n).lang.set('de');
    const fixture = TestBed.createComponent(DocumentPicker);
    fixture.detectChanges();
    await vi.waitFor(() => {
      fixture.detectChanges();
      expect(fixture.nativeElement.querySelectorAll('.pick')).toHaveLength(3);
    });
    return fixture;
  }

  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it('closes with the documents chosen, in the order of the list', async () => {
    const fixture = await open([6], 10);
    const el = fixture.nativeElement as HTMLElement;
    const rows = [...el.querySelectorAll<HTMLButtonElement>('.pick')];
    expect(rows.map((r) => r.getAttribute('aria-pressed'))).toEqual(['false', 'false', 'true']);
    rows[0].click();
    fixture.detectChanges();
    expect(el.querySelector('.add')?.textContent).toContain('Hinzufügen (2)');
    el.querySelector<HTMLButtonElement>('.add')!.click();
    expect(dismiss.mock.calls[0][0].map((d: { id: number }) => d.id)).toEqual([8, 6]);
  });

  it('lets no more be chosen than fit in the message', async () => {
    const fixture = await open([8], 1);
    const el = fixture.nativeElement as HTMLElement;
    const rows = [...el.querySelectorAll<HTMLButtonElement>('.pick')];
    expect(rows.map((r) => r.disabled)).toEqual([false, true, true]);
    expect(el.querySelector('.hint')?.textContent).toContain('Höchstens 1 Dateien');
  });
});
