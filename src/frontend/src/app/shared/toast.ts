import { MatSnackBar } from '@angular/material/snack-bar';

/** Short status message at the top of the screen, styled as in the design (.ka-toast). */
export function showToast(snackBar: MatSnackBar, message: string): void {
  snackBar.open(message, undefined, {
    duration: 1700,
    verticalPosition: 'top',
    panelClass: 'ka-toast',
  });
}
