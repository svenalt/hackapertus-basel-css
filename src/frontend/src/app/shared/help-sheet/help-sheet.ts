import { Component, inject, signal } from '@angular/core';
import { MatBottomSheet, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { MatIconModule } from '@angular/material/icon';
import { MatRippleModule } from '@angular/material/core';
import { Router } from '@angular/router';
import { I18n } from '../../i18n/i18n';

/** How the assistant was opened: back from it reopens the sheet only if it came from there. */
export const assistantEntry = { fromSheet: false };

/** Opens the "Wir sind für Sie da" sheet as a floating card (styles in styles.scss). */
export function openHelpSheet(
  bottomSheet: MatBottomSheet,
  t: I18n['t'],
  { animate = true } = {},
): void {
  bottomSheet.open(HelpSheet, {
    panelClass: animate ? 'ka-sheet-panel' : ['ka-sheet-panel', 'ka-sheet-static'],
    backdropClass: 'ka-sheet-backdrop',
    ariaLabel: t('help.title'),
    autoFocus: 'dialog',
  });
}

/** Help and contact sheet of the login screen; its first row opens the assistant Salus. */
@Component({
  selector: 'app-help-sheet',
  imports: [MatIconModule, MatRippleModule],
  template: `
    <h2 class="row-in" style="--i: 0">{{ t('help.title') }}</h2>

    <button
      class="row row-in"
      style="--i: 1"
      matRipple
      [class.is-pressed]="pressed()"
      (click)="openAssistant($event)"
    >
      <span class="text">
        <span class="title">{{ t('assistant.name') }}</span>
        <span class="sub">{{ t('assistant.tagline') }}</span>
      </span>
      <mat-icon>chevron_right</mat-icon>
    </button>

    <a class="row row-in" style="--i: 2" matRipple href="tel:+41844277277">
      <span class="text">
        <span class="title"
          >{{ t('help.service') }} <small>{{ t('help.serviceHours') }}</small></span
        >
        <span class="sub">0844 277 277</span>
      </span>
      <mat-icon>chevron_right</mat-icon>
    </a>

    <a class="row row-in" style="--i: 3" matRipple href="tel:+41582777777">
      <span class="text">
        <span class="title">{{ t('help.medical') }}</span>
        <span class="sub nowrap">{{ t('help.medicalAvailability') }}</span>
        <span class="sub">+41 58 277 77 77</span>
      </span>
      <mat-icon>chevron_right</mat-icon>
    </a>
  `,
  styles: `
    :host {
      display: block;
      color: var(--ka-navy);
    }
    .row-in {
      animation: ka-row-in 0.4s cubic-bezier(0.2, 0.8, 0.2, 1) calc(0.08s + var(--i) * 0.06s) both;
    }
    h2 {
      margin: 0;
      height: 74px;
      display: flex;
      align-items: center;
      padding: 0 33px;
      border-bottom: 1px solid var(--ka-line);
      font-size: 20px;
      line-height: 1.3;
      font-weight: 500;
    }
    .row {
      position: relative;
      width: 100%;
      min-height: 81px;
      box-sizing: border-box;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 22px 12px 33px;
      border: 0;
      border-bottom: 1px solid var(--ka-line);
      background: none;
      font: inherit;
      color: inherit;
      text-align: left;
      text-decoration: none;
      cursor: pointer;
      overflow: hidden;
      transition:
        background-color 0.15s,
        transform 0.15s;
      &:last-child {
        border-bottom: 0;
      }
      &:hover {
        background-color: var(--ka-bg);
      }
      &.is-pressed {
        background-color: #eef3fa;
        transform: scale(0.985);
      }
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: -2px;
      }
    }
    .text {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .title {
      font-size: 17px;
      line-height: 1.294;
      font-weight: 500;
    }
    small {
      white-space: nowrap;
      font-size: 15px;
      font-weight: 300;
    }
    .sub {
      font-size: 15px;
      line-height: 1.333;
      font-weight: 300;
      color: var(--ka-mid);
    }
    .nowrap {
      white-space: nowrap;
    }
    mat-icon {
      flex: none;
      font-size: 20px;
      width: 20px;
      height: 20px;
    }
  `,
})
export class HelpSheet {
  private readonly router = inject(Router);
  private readonly sheetRef = inject(MatBottomSheetRef<HelpSheet>);
  protected readonly t = inject(I18n).t;
  protected readonly pressed = signal(false);

  openAssistant(event: MouseEvent): void {
    // The assistant opens as a circle from this row (see styles.scss).
    const row = (event.currentTarget as HTMLElement).getBoundingClientRect();
    document.documentElement.style.setProperty('--ka-reveal-y', `${row.top + row.height / 2}px`);
    this.pressed.set(true);
    assistantEntry.fromSheet = true;
    setTimeout(() => {
      void this.router.navigate(['/assistent']).then(() => this.sheetRef.dismiss());
    }, 160);
  }
}
