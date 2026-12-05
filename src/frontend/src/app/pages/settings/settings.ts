import { Component, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormControl,
  FormGroup,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar } from '@angular/material/snack-bar';
import { RouterLink } from '@angular/router';
import { I18n, MessageKey } from '../../i18n/i18n';
import { ApiError, Auth, Language } from '../../shared/auth';
import { showToast } from '../../shared/toast';
import { MIN_PASSWORD } from '../register/register';

/** Each language in its own name, as language pickers show them. */
export const LANGUAGE_NAMES: Record<Language, string> = {
  de: 'Deutsch',
  fr: 'Français',
  it: 'Italiano',
  en: 'English',
};

function samePasswords(group: AbstractControl): ValidationErrors | null {
  const { newPassword, repeat } = group.value as { newPassword: string; repeat: string };
  return repeat && newPassword !== repeat ? { mismatch: true } : null;
}

/**
 * Settings of the logged-in user: name and insurance number to see, email and preferred
 * language (for letters and emails) to change (PATCH /me), and the password (POST /me/password).
 */
@Component({
  selector: 'app-settings',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    RouterLink,
  ],
  templateUrl: './settings.html',
  styleUrls: ['../../shared/page.scss', './settings.scss'],
})
export class Settings {
  protected readonly auth = inject(Auth);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly t = inject(I18n).t;
  protected readonly minPassword = MIN_PASSWORD;
  protected readonly languages = Object.entries(LANGUAGE_NAMES) as [Language, string][];

  protected readonly account = new FormGroup({
    email: new FormControl(this.auth.user()?.email ?? '', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
    language: new FormControl<Language>(this.auth.user()?.preferred_language ?? 'de', { nonNullable: true }),
  });
  protected readonly password = new FormGroup(
    {
      current: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
      newPassword: new FormControl('', {
        nonNullable: true,
        validators: [Validators.required, Validators.minLength(MIN_PASSWORD)],
      }),
      repeat: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    },
    { validators: samePasswords },
  );
  protected readonly hidePassword = signal(true);
  protected readonly busy = signal<'account' | 'password' | null>(null);
  /** The message key of the last failure of each form, empty when none. */
  protected readonly accountError = signal<MessageKey | ''>('');
  protected readonly passwordError = signal<MessageKey | ''>('');

  async saveAccount(): Promise<void> {
    if (this.account.invalid || this.busy()) {
      this.account.markAllAsTouched();
      return;
    }
    this.busy.set('account');
    this.accountError.set('');
    const { email, language } = this.account.getRawValue();
    try {
      await this.auth.updateAccount({ email: email.trim(), preferred_language: language });
      this.account.markAsPristine();
      showToast(this.snackBar, this.t('settings.saved'));
    } catch (error) {
      this.accountError.set(
        error instanceof ApiError && error.status === 409 ? 'settings.emailTaken' : 'settings.saveFailed',
      );
    } finally {
      this.busy.set(null);
    }
  }

  async changePassword(): Promise<void> {
    if (this.password.invalid || this.busy()) {
      this.password.markAllAsTouched();
      return;
    }
    this.busy.set('password');
    this.passwordError.set('');
    const { current, newPassword } = this.password.getRawValue();
    try {
      await this.auth.changePassword(current, newPassword);
      this.password.reset();
      showToast(this.snackBar, this.t('settings.passwordChanged'));
    } catch (error) {
      this.passwordError.set(
        error instanceof ApiError && error.status === 403 ? 'settings.currentWrong' : 'settings.passwordFailed',
      );
    } finally {
      this.busy.set(null);
    }
  }
}
