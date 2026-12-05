import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatRippleModule } from '@angular/material/core';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router, RouterLink } from '@angular/router';
import { I18n } from '../../i18n/i18n';
import { Auth } from '../../shared/auth';
import { showToast } from '../../shared/toast';

/** A chat as GET /chats returns it (src/backend/history.py). */
export interface ChatSummary {
  id: string;
  title: string;
  language: string;
  created_at: string;
  updated_at: string;
}

/** Start page after login: a new chat, the past chats, the documents, logout. */
@Component({
  selector: 'app-account',
  imports: [DatePipe, MatButtonModule, MatIconModule, MatRippleModule, RouterLink],
  templateUrl: './account.html',
  styleUrls: ['../../shared/page.scss', './account.scss'],
})
export class Account implements OnInit {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly t = inject(I18n).t;

  protected readonly chats = signal<ChatSummary[] | null>(null);
  protected readonly failed = signal(false);

  ngOnInit(): void {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      this.chats.set((await (await this.auth.fetch('/chats')).json()) as ChatSummary[]);
    } catch {
      this.failed.set(true);
      if (!this.auth.loggedIn()) void this.router.navigateByUrl('/login', { replaceUrl: true });
    }
  }

  async delete(chat: ChatSummary): Promise<void> {
    if (!confirm(this.t('account.confirmDelete', { title: chat.title }))) return;
    try {
      await this.auth.fetch(`/chats/${encodeURIComponent(chat.id)}`, { method: 'DELETE' });
      this.chats.update((list) => list?.filter((c) => c.id !== chat.id) ?? null);
      showToast(this.snackBar, this.t('account.chatDeleted'));
    } catch {
      showToast(this.snackBar, this.t('account.deleteFailed'));
    }
  }

  logout(): void {
    this.auth.logout();
    void this.router.navigateByUrl('/', { replaceUrl: true });
  }
}
