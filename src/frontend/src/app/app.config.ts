import { ApplicationConfig, inject, provideAppInitializer, provideBrowserGlobalErrorListeners } from '@angular/core';
import {
  provideRouter,
  TitleStrategy,
  ViewTransitionInfo,
  withRouterConfig,
  withViewTransitions,
} from '@angular/router';
import { routes } from './app.routes';
import { I18n } from './i18n/i18n';
import { I18nTitleStrategy } from './i18n/title-strategy';
import { Auth } from './shared/auth';
import { assistantEntry } from './shared/help-sheet/help-sheet';

export type TransitionKind = 'ka-vt-open' | 'ka-vt-close' | 'ka-vt-fade';

/**
 * The animation of a route change (styles.scss). The assistant opens as a circle from
 * the help sheet's row and closes back into it, but only on that way: from and to the
 * welcome screen with the sheet. Every other change, such as the account pages or a
 * new chat from the account, fades.
 */
export function transitionKind(from: string | undefined, to: string | undefined, fromSheet: boolean): TransitionKind {
  if (fromSheet && to === 'assistent') return 'ka-vt-open';
  if (fromSheet && from === 'assistent' && to === '') return 'ka-vt-close';
  return 'ka-vt-fade';
}

/** Marks the kind of a route change, so styles.scss can pick the matching animation. */
function markTransition({ transition, from, to }: ViewTransitionInfo): void {
  const fromPath = from.firstChild?.routeConfig?.path;
  const toPath = to.firstChild?.routeConfig?.path;
  const className = transitionKind(fromPath, toPath, assistantEntry.fromSheet);
  // Past the welcome screen and the assistant, the help sheet's row is no longer where the circle starts.
  if (toPath !== '' && toPath !== 'assistent') assistantEntry.fromSheet = false;
  const root = document.documentElement;
  root.classList.add(className);
  void transition.finished.finally(() => root.classList.remove(className));
}

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    // A saved login sets the language from the start (Auth).
    provideAppInitializer(() => void inject(Auth)),
    provideRouter(
      routes,
      // A back press the assistant uses itself (see stepBackBeforeLeaving) keeps the
      // history position, so the next back still works.
      withRouterConfig({ canceledNavigationResolution: 'computed' }),
      withViewTransitions({
        skipInitialTransition: true,
        onViewTransitionCreated: markTransition,
      }),
    ),
    { provide: TitleStrategy, useClass: I18nTitleStrategy },
    // The first screen appears in the language UI_LANGUAGE sets, not briefly in the device's.
    provideAppInitializer(() => inject(I18n).loadConfigured()),
  ],
};
