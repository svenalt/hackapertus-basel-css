import { Component, inject } from '@angular/core';
import { I18n, Lang, LANGS } from '../../i18n/i18n';

/** Each language in its own words, for the switch and for screen readers. */
const NAMES: Record<Lang, string> = { de: 'Deutsch', fr: 'Français', it: 'Italiano', en: 'English' };

/**
 * DE · FR · IT · EN before login (welcome, login and registration pages). The choice is
 * kept on the device (I18n.pick); once logged in, the language of the account applies.
 */
@Component({
  selector: 'app-language-switch',
  template: `
    <div class="switch" role="group" [attr.aria-label]="t('language.choose')">
      @for (lang of langs; track lang) {
        <button
          type="button"
          [lang]="lang"
          [class.is-on]="i18n.lang() === lang"
          [attr.aria-pressed]="i18n.lang() === lang"
          [attr.aria-label]="names[lang]"
          (click)="i18n.pick(lang)"
        >
          {{ lang.toUpperCase() }}
        </button>
      }
    </div>
  `,
  styles: `
    .switch {
      display: inline-flex;
      gap: 2px;
    }
    button {
      min-width: 36px;
      min-height: 36px;
      padding: 0 6px;
      border: 0;
      border-radius: 8px;
      background: none;
      font: inherit;
      font-size: 13px;
      font-weight: 500;
      letter-spacing: 0.04em;
      color: var(--ka-mid);
      cursor: pointer;
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: -2px;
      }
    }
    .is-on {
      color: var(--ka-navy);
      background: rgba(0, 50, 125, 0.08);
    }
  `,
})
export class LanguageSwitch {
  protected readonly i18n = inject(I18n);
  protected readonly t = this.i18n.t;
  protected readonly langs = LANGS;
  protected readonly names = NAMES;
}
