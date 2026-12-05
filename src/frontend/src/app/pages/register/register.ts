import { Component, computed, inject, signal } from '@angular/core';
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
import { Router, RouterLink } from '@angular/router';
import { I18n, MessageKey } from '../../i18n/i18n';
import { ApiError, Auth } from '../../shared/auth';
import { LANGUAGE_NAMES } from '../../shared/language-switch/language-switch';

export const MIN_PASSWORD = 8;

function samePasswords(group: AbstractControl): ValidationErrors | null {
  const { password, repeat } = group.value as { password: string; repeat: string };
  return repeat && password !== repeat ? { mismatch: true } : null;
}

/**
 * Creates an account (POST /auth/register) and logs in with it. There is no language
 * field: the user's preferred language is the interface language, which follows the device.
 */
@Component({
  selector: 'app-register',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    RouterLink,
  ],
  templateUrl: './register.html',
  styleUrls: ['../../shared/page.scss'],
})
export class Register {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly i18n = inject(I18n);
  protected readonly t = this.i18n.t;
  /** The language the account gets: the one the app shows now (see the note under the form). */
  protected readonly languageName = computed(() => LANGUAGE_NAMES[this.i18n.lang()]);
  protected readonly minPassword = MIN_PASSWORD;

  protected readonly form = new FormGroup(
    {
      firstName: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
      lastName: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
      email: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.email] }),
      insuranceNumber: new FormControl('', {
        nonNullable: true,
        validators: [Validators.required, Validators.pattern(/^[0-9A-Za-z.\-]{3,30}$/)],
      }),
      password: new FormControl('', {
        nonNullable: true,
        validators: [Validators.required, Validators.minLength(MIN_PASSWORD)],
      }),
      repeat: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    },
    { validators: samePasswords },
  );
  protected readonly hidePassword = signal(true);
  protected readonly busy = signal(false);
  /** The message key of the last failure, empty when none. */
  protected readonly error = signal<MessageKey | ''>('');

  async submit(): Promise<void> {
    if (this.form.invalid || this.busy()) {
      this.form.markAllAsTouched();
      return;
    }
    this.busy.set(true);
    this.error.set('');
    const value = this.form.getRawValue();
    try {
      await this.auth.register({
        insurance_number: value.insuranceNumber.trim(),
        first_name: value.firstName.trim(),
        last_name: value.lastName.trim(),
        email: value.email.trim(),
        preferred_language: this.i18n.lang(),
        password: value.password,
      });
      await this.router.navigateByUrl('/konto', { replaceUrl: true });
    } catch (error) {
      this.error.set(error instanceof ApiError && error.status === 409 ? 'register.taken' : 'register.failed');
    } finally {
      this.busy.set(false);
    }
  }
}
