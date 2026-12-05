import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { MatBottomSheet, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatRippleModule } from '@angular/material/core';
import { MatIconModule } from '@angular/material/icon';
import { I18n } from '../../i18n/i18n';
import { Auth } from '../../shared/auth';
import { documentIcon, listDocuments, StoredDocument } from '../../shared/documents';

/**
 * Opens the sheet that lists the user's documents ("Meine Dokumente"). It closes with
 * the document picked, and with nothing when the person closes it.
 */
export function openDocumentPicker(
  bottomSheet: MatBottomSheet,
  t: I18n['t'],
): MatBottomSheetRef<DocumentPicker, StoredDocument> {
  return bottomSheet.open(DocumentPicker, {
    // Not ka-sheet-panel: the assistant page hides that one (styles.scss).
    panelClass: 'ka-rating-panel',
    backdropClass: 'ka-rating-backdrop',
    ariaLabel: t('files.pickTitle'),
    autoFocus: 'dialog',
  });
}

/** A document from "Meine Dokumente" to ask about: what CSS sent and what the user sent before. */
@Component({
  selector: 'app-document-picker',
  imports: [DatePipe, MatButtonModule, MatIconModule, MatRippleModule],
  template: `
    <header>
      <h2>{{ t('files.pickTitle') }}</h2>
      <button
        mat-icon-button
        class="close"
        [attr.aria-label]="t('files.close')"
        (click)="sheetRef.dismiss()"
      >
        <mat-icon>close</mat-icon>
      </button>
    </header>

    @if (documents(); as list) {
      @if (list.length === 0) {
        <p class="empty">{{ t('documents.empty') }}</p>
      } @else {
        <ul>
          @for (document of list; track document.id) {
            <li>
              <button class="pick" matRipple (click)="sheetRef.dismiss(document)">
                <mat-icon aria-hidden="true">{{ icon(document) }}</mat-icon>
                <span class="text">
                  <span class="name">{{ document.filename }}</span>
                  <span class="sub">
                    {{
                      t(document.origin === 'insurer' ? 'documents.fromInsurer' : 'documents.fromYou')
                    }}
                    · {{ document.created_at | date: 'dd.MM.yyyy' }}
                  </span>
                </span>
              </button>
            </li>
          }
        </ul>
      }
    } @else if (failed()) {
      <p class="empty">{{ t('documents.failed') }}</p>
    } @else {
      <p class="empty">{{ t('account.loading') }}</p>
    }
  `,
  styles: `
    :host {
      display: block;
      padding: 18px 22px 22px;
      color: var(--ka-navy);
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
    }
    h2 {
      margin: 0;
      font-size: 18px;
      line-height: 24px;
      font-weight: 500;
    }
    .close {
      --mat-icon-button-state-layer-size: 40px;
      --mat-icon-button-icon-color: var(--ka-mid);
      flex: none;
      margin: -8px -10px -8px 0;
    }
    ul {
      margin: 0 -10px;
      padding: 0;
      list-style: none;
      max-height: 50vh;
      overflow-y: auto;
    }
    li + li {
      border-top: 1px solid var(--ka-line);
    }
    .pick {
      display: flex;
      align-items: center;
      gap: 12px;
      width: 100%;
      min-height: 56px;
      padding: 8px 10px;
      border: 0;
      border-radius: 8px;
      background: none;
      font: inherit;
      color: inherit;
      text-align: left;
      cursor: pointer;
      &:focus-visible {
        outline: 2px solid var(--ka-cyan);
        outline-offset: -2px;
      }
    }
    .text {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }
    .name {
      font-size: 15px;
      line-height: 20px;
      font-weight: 500;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .sub {
      font-size: 13px;
      line-height: 18px;
      color: var(--ka-mid);
    }
    .empty {
      margin: 16px 0;
      color: var(--ka-mid);
      font-size: 15px;
      line-height: 22px;
    }
  `,
})
export class DocumentPicker implements OnInit {
  private readonly auth = inject(Auth);
  protected readonly t = inject(I18n).t;
  protected readonly sheetRef = inject<MatBottomSheetRef<DocumentPicker, StoredDocument>>(MatBottomSheetRef);
  protected readonly documents = signal<StoredDocument[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly icon = documentIcon;

  ngOnInit(): void {
    listDocuments(this.auth).then(
      (list) => this.documents.set(list),
      () => this.failed.set(true),
    );
  }
}
