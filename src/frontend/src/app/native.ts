import { Capacitor } from '@capacitor/core';
import { Keyboard } from '@capacitor/keyboard';

/**
 * Settings that only matter inside the iOS app (Capacitor), not in the browser.
 *
 * The keyboard covers the bottom of the web view, and iOS does not let the Keyboard
 * plugin shrink it (capacitor.config.ts: resize 'none'). So the page does it itself:
 * --ka-keyboard is the keyboard's height, the assistant ends above it, and the
 * ka-keyboard-open class drops the space for the home indicator meanwhile.
 * The plugin also hides iOS's bar with arrows and a check mark above the keyboard.
 */
export function setUpNativeApp(): void {
  if (Capacitor.getPlatform() !== 'ios') return;
  const root = document.documentElement;
  void Keyboard.addListener('keyboardWillShow', ({ keyboardHeight }) => {
    root.style.setProperty('--ka-keyboard', `${keyboardHeight}px`);
    root.classList.add('ka-keyboard-open');
  });
  void Keyboard.addListener('keyboardWillHide', () => {
    root.style.removeProperty('--ka-keyboard');
    root.classList.remove('ka-keyboard-open');
  });
}
