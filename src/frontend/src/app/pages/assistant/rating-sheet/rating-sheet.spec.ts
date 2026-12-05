import { TestBed } from '@angular/core/testing';
import { MAT_BOTTOM_SHEET_DATA, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { I18n } from '../../../i18n/i18n';
import { Exchange } from '../assistant-api';
import { RatingSheet } from './rating-sheet';

describe('RatingSheet', () => {
  let dismiss: ReturnType<typeof vi.fn>;
  /** What the chat hands to the sheet: the rated turn, or nothing. */
  let data: Exchange | undefined;

  beforeEach(() => {
    dismiss = vi.fn();
    data = undefined;
    TestBed.configureTestingModule({
      providers: [
        { provide: MatBottomSheetRef, useValue: { dismiss } },
        { provide: MAT_BOTTOM_SHEET_DATA, useFactory: () => data },
      ],
    });
    TestBed.inject(I18n).lang.set('de');
  });

  /** The sheet, for the rated turn if the chat hands one over. */
  async function open(turn?: Exchange) {
    data = turn;
    const fixture = TestBed.createComponent(RatingSheet);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const type = async (comment: string) => {
      const field = el.querySelector<HTMLTextAreaElement>('textarea')!;
      field.value = comment;
      field.dispatchEvent(new Event('input'));
      await fixture.whenStable();
    };
    return {
      fixture,
      el,
      type,
      reasons: [...el.querySelectorAll<HTMLButtonElement>('.reason')],
      share: el.querySelector<HTMLButtonElement>('button.share'),
      send: el.querySelector<HTMLButtonElement>('button.send')!,
    };
  }

  it('asks for a reason from the fixed list and a comment without personal details', async () => {
    const { el, reasons, send } = await open();
    expect(el.querySelector('h2')?.textContent).toContain('Was war nicht hilfreich?');
    expect(reasons.map((reason) => reason.textContent?.trim())).toEqual([
      'Die Antwort ist falsch',
      'Meine Frage wurde nicht verstanden',
      'Die Antwort ist unklar',
      'Ich habe keine Antwort erhalten',
      'Etwas anderes',
    ]);
    const field = el.querySelector<HTMLTextAreaElement>('textarea')!;
    expect(field.getAttribute('maxlength')).toBe('500');
    expect(el.querySelector(`#${field.getAttribute('aria-describedby')}`)?.textContent).toContain(
      'Bitte keine persönlichen Angaben',
    );
    // Nothing to send yet.
    expect(send.disabled).toBe(true);
  });

  it('sends the chosen reason and the comment', async () => {
    const { fixture, reasons, send, type } = await open();
    reasons[0].click();
    reasons[2].click(); // one reason at a time: the later choice replaces the first
    await fixture.whenStable();
    expect(reasons.map((reason) => reason.getAttribute('aria-pressed'))).toEqual([
      'false',
      'false',
      'true',
      'false',
      'false',
    ]);
    await type('  Zu viele Fachwörter. ');
    expect(send.disabled).toBe(false);
    send.click();
    expect(dismiss).toHaveBeenCalledExactlyOnceWith({
      reason: 'unclear',
      comment: 'Zu viele Fachwörter.',
    });
  });

  it('sends a reason without a comment, and a comment without a reason', async () => {
    const first = await open();
    first.reasons[4].click();
    await first.fixture.whenStable();
    first.send.click();
    expect(dismiss).toHaveBeenLastCalledWith({ reason: 'other' });

    const second = await open();
    await second.type('Die Franchise wurde nicht erklärt.');
    second.send.click();
    expect(dismiss).toHaveBeenLastCalledWith({
      reason: undefined,
      comment: 'Die Franchise wurde nicht erklärt.',
    });
  });

  it('takes a reason back on a second tap, and does not send blanks', async () => {
    const { fixture, reasons, send, type } = await open();
    reasons[1].click();
    reasons[1].click();
    await type('   ');
    await fixture.whenStable();
    expect(send.disabled).toBe(true);
  });

  const TURN: Exchange = { question: 'Was ist eine Franchise?', answer: 'Ein fester Jahresbetrag.' };

  it('offers to share the question and the answer, and leaves the box empty', async () => {
    const { el, share, send, reasons, fixture } = await open(TURN);
    expect(share?.getAttribute('role')).toBe('checkbox');
    expect(share?.getAttribute('aria-checked')).toBe('false');
    expect(share?.textContent).toContain('Diese Frage und die Antwort');
    expect(el.querySelector(`#${share?.getAttribute('aria-describedby')}`)?.textContent).toContain(
      'vor dem Speichern automatisch entfernt',
    );
    // Without a tick the turn stays in the chat, whatever else is sent.
    reasons[0].click();
    await fixture.whenStable();
    send.click();
    expect(dismiss).toHaveBeenCalledExactlyOnceWith({ reason: 'wrong' });
  });

  it('sends the turn when the person ticks the box, also without a reason', async () => {
    const { share, send, fixture } = await open(TURN);
    expect(send.disabled).toBe(true);
    share!.click();
    await fixture.whenStable();
    expect(share!.getAttribute('aria-checked')).toBe('true');
    expect(send.disabled).toBe(false);
    send.click();
    expect(dismiss).toHaveBeenCalledExactlyOnceWith({ reason: undefined, shared: TURN });
  });

  it('takes the tick back on a second tap', async () => {
    const { share, send, type, fixture } = await open(TURN);
    share!.click();
    share!.click();
    await type('Zu lang.');
    await fixture.whenStable();
    send.click();
    expect(dismiss).toHaveBeenCalledExactlyOnceWith({ reason: undefined, comment: 'Zu lang.' });
  });

  it('offers nothing to share without a turn', async () => {
    const { share } = await open();
    expect(share).toBeNull();
  });

  it('closes without a rating detail from the close button', async () => {
    const { el } = await open();
    const close = el.querySelector<HTMLButtonElement>('button.close')!;
    expect(close.getAttribute('aria-label')).toBe('Schliessen');
    close.click();
    expect(dismiss).toHaveBeenCalledExactlyOnceWith();
  });
});
