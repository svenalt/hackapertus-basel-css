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

The KI-Assistent page sends questions to the voicebot API (`src/backend`, see its
README). The development server forwards `/ask` to `http://localhost:8000`
(`proxy.conf.json`), so start the API there first. Its `CSS_APP_BACKEND` variable decides
what answers: the demo script (default), Apertus or Claude.

To run the frontend together with the API and speech-to-text in containers, run this
from the repo root and open http://localhost:8080. In the container, nginx serves the
built app and forwards `/ask` to the API (`nginx.conf`):

```bash
docker compose up --build
```

Once the server is running, open your browser and navigate to `http://localhost:4200/`. The application will automatically reload whenever you modify any of the source files.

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

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.
