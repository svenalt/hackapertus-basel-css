import { Component, computed, inject, signal } from '@angular/core';
import { MatBottomSheet, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { I18n } from '../../../i18n/i18n';
import { MAX_COMMENT_CHARS, RATING_REASONS, RatingDetails, RatingReason } from '../assistant-api';

/**
 * Opens the sheet that asks what was wrong with an answer rated down. It closes with
 * the reason and comment when the person sends them, and with nothing otherwise.
 */
export function openRatingSheet(
  bottomSheet: MatBottomSheet,
  t: I18n['t'],
): MatBottomSheetRef<RatingSheet, RatingDetails> {
  return bottomSheet.open(RatingSheet, {
    // Not ka-sheet-panel: the assistant page hides that one (styles.scss).
    panelClass: 'ka-rating-panel',
    backdropClass: 'ka-rating-backdrop',
    ariaLabel: t('chat.rate.title'),
    autoFocus: 'dialog',
  });
}

/** Why an answer was not helpful: a reason from a fixed list and a comment, both optional. */
@Component({
  selector: 'app-rating-sheet',
  imports: [MatButtonModule, MatIconModule],
  template: `
    <header>
      <h2>{{ t('chat.rate.title') }}</h2>
      <button
        mat-icon-button
        class="close"
        [attr.aria-label]="t('chat.rate.close')"
        (click)="sheetRef.dismiss()"
      >
        <mat-icon>close</mat-icon>
      </button>
    </header>

    <div class="reasons" role="group" [attr.aria-label]="t('chat.rate.title')">
      @for (option of reasons; track option) {
        <button
          type="button"
          class="reason"
          [class.is-on]="reason() === option"
          [attr.aria-pressed]="reason() === option"
          (click)="reason.set(reason() === option ? undefined : option)"
        >
          {{ label(option) }}
        </button>
      }
    </div>

    <label for="ka-rating-comment">{{ t('chat.rate.comment') }}</label>
    <textarea
      id="ka-rating-comment"
      rows="3"
      aria-describedby="ka-rating-hint"
      [attr.maxlength]="maxChars"
      [value]="comment()"
      (input)="comment.set($any($event.target).value)"
    ></textarea>
    <p id="ka-rating-hint" class="hint">{{ t('chat.rate.hint') }}</p>

    <button mat-flat-button class="send" [disabled]="!canSend()" (click)="send()">
      {{ t('chat.rate.send') }}
    </button>
  `,
  styles: `
    :host {
      display: block;
      padding: 18px 22px 22px;
      color: var(--ka-navy);
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 14px;
    }
    h2 {
      margin: 0;
      font-size: 18px;
      line-height: 24px;
      font-weight: 500;
    }
    .close {
      --mat-icon-button-state-layer-size: 40px;
      --mat-icon-button-icon-color: var(--ka-mid);
      flex: none;
      margin: -8px -10px -8px 0;
    }
    .reasons {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .reason {
      min-height: 36px;
      padding: 6px 14px;
      border-radius: 18px;
      border: 1px solid var(--ka-chip-line);
      background: #fff;
      font: inherit;
      font-size: 14px;
      line-height: 20px;
      font-weight: 500;
      color: var(--ka-mid);
      text-align: left;
      cursor: pointer;
      transition:
        background-color 0.15s,
        border-color 0.15s,
        color 0.15s;
      &.is-on {
        background: var(--ka-navy);
        border-color: var(--ka-navy);
        color: #fff;
      }
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: 2px;
      }
    }
    label {
      display: block;
      margin: 18px 0 6px;
      font-size: 14px;
      line-height: 20px;
      font-weight: 500;
    }
    textarea {
      display: block;
      width: 100%;
      box-sizing: border-box;
      padding: 10px 12px;
      border: 1px solid var(--ka-chip-line);
      border-radius: 10px;
      background: var(--ka-bg);
      font: inherit;
      font-size: 15px;
      line-height: 22px;
      color: var(--ka-navy);
      resize: none;
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: 0;
      }
    }
    .hint {
      margin: 6px 0 16px;
      font-size: 13px;
      line-height: 18px;
      font-weight: 300;
      color: var(--ka-mid);
    }
    .send.mat-mdc-unelevated-button {
      --mat-button-filled-container-shape: 22px;
      --mat-button-filled-container-height: 44px;
      --mat-button-filled-label-text-weight: 500;
      --mat-button-filled-label-text-color: #fff;
      width: 100%;
      &:not(:disabled) {
        background: var(--ka-login-gradient);
      }
    }
  `,
})
export class RatingSheet {
  protected readonly sheetRef = inject(MatBottomSheetRef<RatingSheet, RatingDetails>);
  protected readonly t = inject(I18n).t;
  protected readonly reasons = RATING_REASONS;
  protected readonly maxChars = MAX_COMMENT_CHARS;
  protected readonly reason = signal<RatingReason | undefined>(undefined);
  protected readonly comment = signal('');
  protected readonly canSend = computed(() => !!this.reason() || !!this.comment().trim());

  protected label(reason: RatingReason): string {
    return this.t(`chat.rate.reason.${reason}` as const);
  }

  protected send(): void {
    if (!this.canSend()) return;
    const comment = this.comment().trim().slice(0, MAX_COMMENT_CHARS);
    this.sheetRef.dismiss({ reason: this.reason(), ...(comment ? { comment } : {}) });
  }
}
