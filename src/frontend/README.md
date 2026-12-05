# VoicebotUi

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 22.3.0.

## Requirements and installation

Requires Node.js 24 and npm. Install the dependencies once, and again after `package.json` changes:

```bash
npm install
```

The `ng ...` commands below need the Angular CLI installed globally. Without it, run
them through `npx` (for example `npx ng generate component component-name`) or use the
npm scripts shown next to them.

## Development server

To start a local development server, run:

```bash
ng serve
```

or, without a global Angular CLI:

```bash
npm start
```

Once the server is running, open your browser and navigate to `http://localhost:4200/`. The application will automatically reload whenever you modify any of the source files.

The KI-Assistent page sends questions to the voicebot API (`src/backend`, see its
README), in the interface language, with the first attached file as the document. The
development server forwards `/ask`, `/ask/stream` and `/feedback` to
`http://localhost:8000` (`proxy.conf.json`), so start the API there first. Its
`CSS_APP_BACKEND` variable decides what answers: the demo script (default), Apertus or
Claude.

The chat asks with `POST /ask/stream`: the transcript of a voice message shows as soon
as the speech is recognised, and the answer types itself sentence by sentence while the
API still writes it. The finished answer is the valid one. Where it differs from what
was typed (a check in the API changed the text), it is typed again from there. Once the
answer is finished, the next step (`answer.next_step`) and a note on the limits of the
answer (`answer.uncertainty`: general information, not advice; for a calculation its
assumptions) show below it, then the sources, the hotline button and the thumbs. In a
call they are shown, not read aloud.

Below each answer from the API are two thumbs. A thumb is sent at once (`POST /feedback`
with the answer's `turn_id`). A thumb down also opens a sheet
(`pages/assistant/rating-sheet/`) with a list of reasons and an optional comment; closing
it without sending keeps the thumb. The sheet also has a box "share this question and the
answer to improve the assistant". It is empty at first. Only when the person ticks it does
the chat send the question (the transcript of a spoken one) and the answer of that turn
with the rating; the API takes personal data out before it keeps them, and documents are
never sent. The API only keeps ratings when its
`INTERACTION_LOG_DIR` is set (see "Interaction records and ratings" in its README).

Below an answer, the chat links the pages the answer rests on (`answer.sources` of the
API): one link per page, opened in a new tab, with who publishes the page as its text.
The demo script has no sources, so it shows no links.

### Reading aloud and the hands-free conversation

Both use the text-to-speech service (`src/tts`, see its README) through `POST /speak`,
separately from `/ask`: when it is down, the chat still works and only the voice is
missing. The development server forwards `/speak` to `http://localhost:8002`
(`proxy.conf.json`); start the service there with `uv run uvicorn api:app --port 8002`
in `src/tts`.

- **Vorlesen.** The speaker button below an answer reads it aloud
  (`pages/assistant/speech-api.ts`). While the voice starts (an Inference Endpoint
  scaled to zero), the chat says to try again in a minute.
- **Gespräch.** "Gespräch starten" in the header replaces the composer with the call bar
  (`call-bar.ts`: who is speaking, "Fertig", mute, "Gespräch beenden"). The microphone stays
  on, and `conversation.ts` runs the turns: a voice activity detector hears when the
  caller starts and stops (700 ms of silence ends a turn), the turn goes to
  `POST /ask/stream` with `spoken=true` (a short spoken answer, see the API's README),
  and each sentence is sent to `/speak` as soon as it is written and played in order
  (`speech-queue.ts`, `player.ts`), so the voice starts before the answer is complete.
  Speaking over the bot makes it quieter, then stops it once the speech is confirmed.
  While the answer is not there yet, short filler phrases fill the silence.
- **Voice activity detection** runs in the browser, so the audio for it never leaves the
  device: Silero VAD with ONNX Runtime Web (`vad.ts`), loaded only when a call starts.
  The build copies its model, worklet and WebAssembly files to `/vad/` (`angular.json`).
  If they cannot load, a simple loudness detector takes over (`energy-vad.ts`), which
  works with headphones in a quiet room but is weaker with background noise.

To run the frontend together with the API, speech-to-text and text-to-speech in
containers, run this from the repo root and open http://localhost:8080. In the container,
nginx serves the built app, forwards `/ask`, `/ask/stream` and `/feedback` to the API and
`/speak` to the text-to-speech service, and serves the voice activity detection files
under `/vad/` with their types (`nginx.conf`):

```bash
docker compose up --build
```

### Opening the app from a phone on the same network

Browsers allow the microphone only on `localhost` or over HTTPS. To open the app from a
phone (or another computer) on the same WiFi, with the microphone working:

```bash
npm start -- --host 0.0.0.0 --ssl
```

Then, on the phone, open `https://<laptop-IP>:4200` (find the laptop's IP address in its
network settings) and accept the certificate warning: the certificate is self-signed.

- Anyone on that network can open the app while the server runs this way: use it only
  when needed.
- If the phone cannot connect, the laptop's firewall may be blocking port 4200, or the
  WiFi may isolate devices from each other (common on event and guest networks). A phone
  hotspot usually works.

## Languages

The interface is in German, French, Italian and English. Before login, the switch
DE · FR · IT · EN on the welcome, login and registration pages
(`shared/language-switch/`) sets it; the choice is kept on the device and becomes the
language of a new account. Without one, `UI_LANGUAGE` in `.env` at the repo root (`de`,
`fr`, `it` or `en`) sets it: the backend passes it on in `GET /config`, which the app reads once at its start
(`I18n.loadConfigured`). Unset, or when the backend does not answer, the language set in
the phone's settings decides: the first language in the device's list that the app has
(Swiss German counts as German), else German; a change in the settings applies at once.
Once logged in, the language the user chose at registration or in Settings applies,
also to the questions sent; after logout the one before login again.

All texts are in `src/app/i18n/messages/`: `de.ts` is the source, `fr.ts`, `it.ts` and
`en.ts` must have the same keys (the build fails otherwise). In a template, inject the
service and call it:

```ts
protected readonly t = inject(I18n).t;
```

```html
<h1>{{ t('welcome.title') }}</h1>
<button [attr.aria-label]="t('files.remove', { name: file.name })">…</button>
```

To add a text, add its key to all four files. Route titles in `app.routes.ts` are
keys too. The demo answers of the assistant are in `assistant-api.ts`, per language.

## Code scaffolding

Angular CLI includes powerful code scaffolding tools. To generate a new component, run:

```bash
ng generate component component-name
```

For a complete list of available schematics (such as `components`, `directives`, or `pipes`), run:

```bash
ng generate --help
```

## Building

To build the project run:

```bash
ng build
```

or, without a global Angular CLI:

```bash
npm run build
```

This will compile your project and store the build artifacts in the `dist/` directory. By default, the production build optimizes your application for performance and speed.

## Running unit tests

To execute unit tests with the [Vitest](https://vitest.dev/) test runner, use the following command:

```bash
ng test
```

or, without a global Angular CLI:

```bash
npm test
```

This keeps watching for changes. To run the tests once and exit:

```bash
npx ng test --watch=false
```

## Mobile app (iOS and Android)

The same Angular app also runs as the native app "myCSS", wrapped with
[Capacitor](https://capacitorjs.com/). The native projects are in `ios/` and `android/`;
`capacitor.config.ts` holds the app ID, the name and the plugin settings.

Requires Xcode (iOS) or Android Studio (Android). After every change to the Angular
code, build it and copy it into the native projects; the app runs this copy, not the
development server:

```bash
npm run cap:sync      # both platforms
npm run ios           # build, copy, and open the project in Xcode
npm run android       # build, copy, and open the project in Android Studio
```

In Xcode, pick a simulator or a connected iPhone next to the Run button, then press ⌘R.
A real iPhone also needs your Apple developer team under *Signing & Capabilities*.

To have the iOS simulator follow your changes without Xcode, run:

```bash
npm run ios:live
```

It builds everything once and starts the app in the simulator. After that, every saved
change in `src/`, `public/`, `angular.json`, `capacitor.config.ts` or the native code in
`ios/App/App/` builds the Angular app, copies it into the iOS project, builds the iOS app
and restarts it, in a few seconds. Stop it with Ctrl+C. It uses the booted iPhone
simulator, else boots the first one; pick another with
`IOS_SIMULATOR="iPhone 17 Pro" npm run ios:live` (a name or a UDID).

What is different in the app (only there, the browser is unchanged):

- The keyboard: the assistant page ends above it, so the text row stays visible
  (`src/app/native.ts`, `@capacitor/keyboard`).
- When the microphone is blocked, the hint points to the phone's settings
  (`mic.howTo.iosApp`, `mic.howTo.androidApp`).
- A sent file opens in the app's own viewer instead of a new browser tab.
- iOS shows its own dialogs (file picker, microphone prompt) in German, French or
  English: the languages are declared in `ios/App/App/Info.plist`, the microphone text
  is in `ios/App/App/*.lproj/InfoPlist.strings`.
- App icon: `ios/App/App/Assets.xcassets/AppIcon.appiconset/` and
  `android/app/src/main/res/mipmap-*`; launch screen: `Splash.imageset` and
  `android/app/src/main/res/drawable*/splash.png`.

The iOS simulator treats the Mac's keyboard as a connected hardware keyboard and then
hides the on-screen keyboard. To see it, press ⌘K in the simulator (*Device → Keyboard
→ Toggle Software Keyboard*).

### UI tests in Xcode

`ios/App/AppUITests/` taps through the app as a user would, in German: welcome screen,
help sheet, typing and sending, the keyboard, recording, attaching and opening a photo.
Run them with ⌘U in Xcode, or:

```bash
cd ios/App
xcrun simctl addmedia booted photo.jpg   # once: a photo for the attachment test
xcodebuild test -project App.xcodeproj -scheme App \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5'
```

Without `OS=`, xcodebuild takes the newest installed iOS, which may not have that
simulator. `xcodebuild -project App.xcodeproj -scheme App -showdestinations` lists the
ones there are.

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.
