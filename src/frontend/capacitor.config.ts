import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'ch.hackapertus.voicebot',
  appName: 'myCSS',
  webDir: 'dist/voicebot-ui/browser',
  plugins: {
    Keyboard: {
      // iOS keeps the web view full height ('native' has no effect, the web view is the
      // root view), so the page makes room for the keyboard itself: src/app/native.ts.
      resize: 'none',
    },
  },
};

export default config;
