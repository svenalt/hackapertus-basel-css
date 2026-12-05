import { Component, inject } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { I18n, Lang, LANGS } from '../../i18n/i18n';

/** Each language in its own words, for the menu and for screen readers. */
export const LANGUAGE_NAMES: Record<Lang, string> = { de: 'Deutsch', fr: 'Français', it: 'Italiano', en: 'English' };

/**
 * A drop-down to choose the language before login, at the top right of the welcome
 * page, next to the help button. The choice is kept on the device (I18n.pick); once logged in, the language
 * of the account applies.
 */
@Component({
  selector: 'app-language-switch',
  imports: [MatIconModule, MatMenuModule],
  template: `
    <button
      type="button"
      class="trigger"
      [matMenuTriggerFor]="menu"
      [attr.aria-label]="t('language.choose') + ': ' + names[i18n.lang()]"
    >
      <mat-icon aria-hidden="true">language</mat-icon>
      <span>{{ i18n.lang().toUpperCase() }}</span>
      <mat-icon class="arrow" aria-hidden="true">arrow_drop_down</mat-icon>
    </button>
    <mat-menu #menu="matMenu" class="ka-menu" xPosition="before">
      @for (lang of langs; track lang) {
        <button
          mat-menu-item
          role="menuitemradio"
          [lang]="lang"
          [attr.aria-checked]="i18n.lang() === lang"
          (click)="i18n.pick(lang)"
        >
          <mat-icon aria-hidden="true">{{ i18n.lang() === lang ? 'check' : '' }}</mat-icon>
          <span>{{ names[lang] }}</span>
        </button>
      }
    </mat-menu>
  `,
  styles: `
    .trigger {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      min-height: 40px;
      padding: 0 4px 0 8px;
      border: 0;
      border-radius: 8px;
      background: none;
      font: inherit;
      font-size: 14px;
      font-weight: 500;
      letter-spacing: 0.04em;
      color: var(--ka-navy);
      cursor: pointer;
      mat-icon {
        font-size: 20px;
        width: 20px;
        height: 20px;
      }
      .arrow {
        margin-left: -4px;
      }
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: -2px;
      }
    }
  `,
})
export class LanguageSwitch {
  protected readonly i18n = inject(I18n);
  protected readonly t = this.i18n.t;
  protected readonly langs = LANGS;
  protected readonly names = LANGUAGE_NAMES;
}
