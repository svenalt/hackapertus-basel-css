import { Routes } from '@angular/router';
import { Home } from './pages/home/home';
import { Welcome } from './pages/welcome/welcome';

export const routes: Routes = [
  { path: '', component: Welcome, title: 'myCSS Prototyp – Willkommen' },
  { path: 'home', component: Home, title: 'myCSS Prototyp – Übersicht' },
  { path: '**', redirectTo: '' },
];
