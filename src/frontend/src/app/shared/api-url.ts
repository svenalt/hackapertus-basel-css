import { InjectionToken } from '@angular/core';

/**
 * Base URL of the voicebot API (src/backend). Empty: the same origin as the app; in
 * development `ng serve` forwards the API paths to the backend (proxy.conf.json).
 */
export const API_URL = new InjectionToken<string>('API_URL', {
  factory: () => '',
});
