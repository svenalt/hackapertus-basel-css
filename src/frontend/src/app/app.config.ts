import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import {
  provideRouter,
  TitleStrategy,
  ViewTransitionInfo,
  withRouterConfig,
  withViewTransitions,
} from '@angular/router';
import { routes } from './app.routes';
import { I18nTitleStrategy } from './i18n/title-strategy';

/** Marks the direction of a route change, so styles.scss can pick the matching animation. */
function markTransitionDirection({ transition, to }: ViewTransitionInfo): void {
  const root = document.documentElement;
  const className = to.firstChild?.routeConfig?.path === 'assistent' ? 'ka-vt-open' : 'ka-vt-close';
  root.classList.add(className);
  void transition.finished.finally(() => root.classList.remove(className));
}

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(
      routes,
      // A back press the assistant uses itself (see stepBackBeforeLeaving) keeps the
      // history position, so the next back still works.
      withRouterConfig({ canceledNavigationResolution: 'computed' }),
      withViewTransitions({
        skipInitialTransition: true,
        onViewTransitionCreated: markTransitionDirection,
      }),
    ),
    { provide: TitleStrategy, useClass: I18nTitleStrategy },
  ],
};
