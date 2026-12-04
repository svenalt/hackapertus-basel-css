import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar } from '@angular/material/snack-bar';
import { RouterLink } from '@angular/router';
import { I18n } from '../../i18n/i18n';
import { Auth, downloadDocument } from '../../shared/auth';
import { showToast } from '../../shared/toast';

/** A document as GET /documents returns it (src/backend/history.py). */
export interface StoredDocument {
  id: number;
  filename: string;
  content_type: string;
  size_bytes: number;
  /** The chat it was sent in; null once that chat is deleted. */
  chat_id: string | null;
  chat_title: string | null;
  created_at: string;
}

/** "Meine Dokumente": what the user sent in chats, to download or to go back to its chat. */
@Component({
  selector: 'app-documents',
  imports: [DatePipe, DecimalPipe, MatButtonModule, MatIconModule, RouterLink],
  templateUrl: './documents.html',
  styleUrls: ['../../shared/page.scss', './documents.scss'],
})
export class Documents implements OnInit {
  private readonly auth = inject(Auth);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly t = inject(I18n).t;

  protected readonly documents = signal<StoredDocument[] | null>(null);
  protected readonly failed = signal(false);

  ngOnInit(): void {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      this.documents.set((await (await this.auth.fetch('/documents')).json()) as StoredDocument[]);
    } catch {
      this.failed.set(true);
    }
  }

  download(document: StoredDocument): void {
    downloadDocument(this.auth, document.id, document.filename).catch(() =>
      showToast(this.snackBar, this.t('files.downloadFailed')),
    );
  }

  icon(document: StoredDocument): string {
    return document.content_type.startsWith('image/') ? 'image' : 'description';
  }
}
