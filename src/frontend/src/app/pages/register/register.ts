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
import { Router, RouterLink } from '@angular/router';
import { ApiError, Auth, Language } from '../../shared/auth';

export const MIN_PASSWORD = 8;

function samePasswords(group: AbstractControl): ValidationErrors | null {
  const { password, repeat } = group.value as { password: string; repeat: string };
  return repeat && password !== repeat ? { mismatch: true } : null;
}

/** Creates an account (POST /auth/register) and logs in with it. */
@Component({
  selector: 'app-register',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    RouterLink,
  ],
  templateUrl: './register.html',
  styleUrls: ['../../shared/page.scss'],
})
export class Register {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);

  protected readonly languages: { value: Language; label: string }[] = [
    { value: 'de', label: 'Deutsch' },
    { value: 'fr', label: 'Français' },
    { value: 'it', label: 'Italiano' },
    { value: 'en', label: 'English' },
  ];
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
      language: new FormControl<Language>('de', { nonNullable: true }),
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
  protected readonly error = signal('');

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
        preferred_language: value.language,
        password: value.password,
      });
      await this.router.navigateByUrl('/konto', { replaceUrl: true });
    } catch (error) {
      this.error.set(
        error instanceof ApiError && error.status === 409
          ? 'Für diese Versicherten-Nummer oder E-Mail-Adresse gibt es schon ein Konto.'
          : 'Die Registrierung ist im Moment nicht möglich. Bitte prüfen Sie Ihre Angaben oder versuchen Sie es später noch einmal.',
      );
    } finally {
      this.busy.set(false);
    }
  }
}
