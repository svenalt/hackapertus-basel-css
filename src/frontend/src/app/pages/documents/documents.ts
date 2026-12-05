import { DatePipe, DecimalPipe, NgTemplateOutlet } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatRippleModule } from '@angular/material/core';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar } from '@angular/material/snack-bar';
import { RouterLink } from '@angular/router';
import { I18n } from '../../i18n/i18n';
import { Auth, downloadDocument } from '../../shared/auth';
import { documentIcon, listDocuments, StoredDocument } from '../../shared/documents';
import { showToast } from '../../shared/toast';

/**
 * "Meine Dokumente": what CSS sent the user (statements of benefits) and what they sent
 * in chats. Each one can be downloaded, asked about in a new chat, or its chat reopened.
 */
@Component({
  selector: 'app-documents',
  imports: [DatePipe, DecimalPipe, MatButtonModule, MatIconModule, MatRippleModule, NgTemplateOutlet, RouterLink],
  templateUrl: './documents.html',
  styleUrls: ['../../shared/page.scss', './documents.scss'],
})
export class Documents implements OnInit {
  private readonly auth = inject(Auth);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly t = inject(I18n).t;

  protected readonly documents = signal<StoredDocument[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly fromInsurer = computed(() =>
    (this.documents() ?? []).filter((d) => d.origin === 'insurer'),
  );
  protected readonly fromYou = computed(() =>
    (this.documents() ?? []).filter((d) => d.origin !== 'insurer'),
  );
  protected readonly icon = documentIcon;

  ngOnInit(): void {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      this.documents.set(await listDocuments(this.auth));
    } catch {
      this.failed.set(true);
    }
  }

  download(document: StoredDocument): void {
    downloadDocument(this.auth, document.id, document.filename).catch(() =>
      showToast(this.snackBar, this.t('files.downloadFailed')),
    );
  }
}
