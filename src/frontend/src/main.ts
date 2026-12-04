import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';
import { setUpNativeApp } from './app/native';

setUpNativeApp();

bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
