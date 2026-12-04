import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ApiError, Auth } from '../../shared/auth';

/** Login with insurance number and password; then the page asked for, or the account. */
@Component({
  selector: 'app-login',
  imports: [ReactiveFormsModule, MatButtonModule, MatFormFieldModule, MatIconModule, MatInputModule, RouterLink],
  templateUrl: './login.html',
  styleUrls: ['../../shared/page.scss'],
})
export class Login {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly next = inject(ActivatedRoute).snapshot.queryParamMap.get('weiter') ?? '/konto';

  protected readonly form = new FormGroup({
    insuranceNumber: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    password: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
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
    const { insuranceNumber, password } = this.form.getRawValue();
    try {
      await this.auth.login(insuranceNumber, password);
      // Only paths inside the app, never another site.
      await this.router.navigateByUrl(this.next.startsWith('/') && !this.next.startsWith('//') ? this.next : '/konto', {
        replaceUrl: true,
      });
    } catch (error) {
      this.error.set(
        error instanceof ApiError && error.status === 401
          ? 'Versicherten-Nummer oder Passwort ist falsch.'
          : 'Login ist im Moment nicht möglich. Bitte versuchen Sie es später noch einmal.',
      );
    } finally {
      this.busy.set(false);
    }
  }
}
