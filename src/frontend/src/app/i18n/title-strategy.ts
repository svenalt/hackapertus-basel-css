import { effect, inject, Injectable } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { RouterStateSnapshot, TitleStrategy } from '@angular/router';
import { I18n, MessageKey } from './i18n';

/** Route titles are message keys; the tab title follows the language. */
@Injectable()
export class I18nTitleStrategy extends TitleStrategy {
  private readonly title = inject(Title);
  private readonly i18n = inject(I18n);
  private key: MessageKey | undefined;

  constructor() {
    super();
    effect(() => {
      this.i18n.lang();
      if (this.key) this.title.setTitle(this.i18n.t(this.key));
    });
  }

  override updateTitle(snapshot: RouterStateSnapshot): void {
    this.key = this.buildTitle(snapshot) as MessageKey | undefined;
    this.title.setTitle(this.key ? this.i18n.t(this.key) : this.i18n.t('app.title'));
  }
}
