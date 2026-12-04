import { Routes } from '@angular/router';
import { Account } from './pages/account/account';
import { Assistant, stepBackBeforeLeaving } from './pages/assistant/assistant';
import { Documents } from './pages/documents/documents';
import { Login } from './pages/login/login';
import { Register } from './pages/register/register';
import { Welcome } from './pages/welcome/welcome';
import { requireLogin } from './shared/auth';

export const routes: Routes = [
  { path: '', component: Welcome, title: 'CSS · Willkommen' },
  { path: 'login', component: Login, title: 'CSS · Login' },
  { path: 'registrieren', component: Register, title: 'CSS · Registrieren' },
  { path: 'konto', component: Account, title: 'CSS · Mein Konto', canActivate: [requireLogin] },
  { path: 'dokumente', component: Documents, title: 'CSS · Meine Dokumente', canActivate: [requireLogin] },
  // Open to everyone from the help sheet; with a login the chat is stored (?chat=<id> reopens one).
  {
    path: 'assistent',
    component: Assistant,
    title: 'CSS · KI-Assistent',
    canDeactivate: [stepBackBeforeLeaving],
  },
  { path: '**', redirectTo: '' },
];
