import { Routes } from '@angular/router';
import { Account } from './pages/account/account';
import { Assistant, stepBackBeforeLeaving } from './pages/assistant/assistant';
import { Documents } from './pages/documents/documents';
import { Login } from './pages/login/login';
import { Register } from './pages/register/register';
import { Settings } from './pages/settings/settings';
import { Welcome } from './pages/welcome/welcome';
import { requireLogin } from './shared/auth';

export const routes: Routes = [
  { path: '', component: Welcome, title: 'title.welcome' },
  { path: 'login', component: Login, title: 'title.login' },
  { path: 'registrieren', component: Register, title: 'title.register' },
  { path: 'konto', component: Account, title: 'title.account', canActivate: [requireLogin] },
  { path: 'einstellungen', component: Settings, title: 'title.settings', canActivate: [requireLogin] },
  { path: 'dokumente', component: Documents, title: 'title.documents', canActivate: [requireLogin] },
  // Open to everyone from the help sheet; with a login the chat is stored (?chat=<id> reopens one).
  {
    path: 'assistent',
    component: Assistant,
    title: 'title.assistant',
    canDeactivate: [stepBackBeforeLeaving],
  },
  { path: '**', redirectTo: '' },
];
