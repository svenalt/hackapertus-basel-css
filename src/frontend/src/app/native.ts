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
 *
 * Text follows the iPhone's text size (Settings → Display & Brightness → Text Size, and
 * Accessibility → Larger Text): see followTextSize.
 */
export function setUpNativeApp(): void {
  if (Capacitor.getPlatform() !== 'ios') return;
  followTextSize();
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

/** iOS's body text at the standard text size, in px. */
const STANDARD_BODY = 17;
/** Smallest and largest text scale; beyond that the fixed-height parts (the dock) overflow. */
export const TEXT_SCALE = { min: 0.85, max: 1.4 } as const;

/**
 * The text scale for a body size of iOS's Dynamic Type, bounded by TEXT_SCALE.
 * 17 px (the standard) gives 1.
 */
export function textScale(bodyPx: number): number {
  if (!(bodyPx > 0)) return 1;
  return Math.min(TEXT_SCALE.max, Math.max(TEXT_SCALE.min, bodyPx / STANDARD_BODY));
}

/**
 * Scales all text of the page with the iPhone's text size. The styles are in px, so the
 * web view would ignore it; WebKit gives the size as the font -apple-system-body, and
 * -webkit-text-size-adjust scales the text by it (as Capacitor's text-zoom plugin does).
 * Checked again whenever the app comes back to the front, where the setting is changed.
 */
function followTextSize(): void {
  const probe = document.createElement('span');
  probe.setAttribute('aria-hidden', 'true');
  probe.style.cssText = 'position:absolute;visibility:hidden;font:-apple-system-body';
  document.body.appendChild(probe);
  const apply = () => {
    const scale = textScale(parseFloat(getComputedStyle(probe).fontSize));
    document.body.style.setProperty('-webkit-text-size-adjust', `${Math.round(scale * 100)}%`);
  };
  apply();
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') apply();
  });
}
