import { Routes } from '@angular/router';
import { Assistant, stepBackBeforeLeaving } from './pages/assistant/assistant';
import { Welcome } from './pages/welcome/welcome';

export const routes: Routes = [
  { path: '', component: Welcome, title: 'title.welcome' },
  {
    path: 'assistent',
    component: Assistant,
    title: 'title.assistant',
    canDeactivate: [stepBackBeforeLeaving],
  },
  { path: '**', redirectTo: '' },
];
