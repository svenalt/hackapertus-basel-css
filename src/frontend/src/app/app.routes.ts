import { Routes } from '@angular/router';
import { Assistant, stepBackBeforeLeaving } from './pages/assistant/assistant';
import { Welcome } from './pages/welcome/welcome';

export const routes: Routes = [
  { path: '', component: Welcome, title: 'CSS · Willkommen' },
  {
    path: 'assistent',
    component: Assistant,
    title: 'CSS · KI-Assistent',
    canDeactivate: [stepBackBeforeLeaving],
  },
  { path: '**', redirectTo: '' },
];
