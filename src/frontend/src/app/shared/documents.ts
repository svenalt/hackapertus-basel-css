import { Auth } from './auth';

/** A document as GET /documents returns it (src/backend/history.py). */
export interface StoredDocument {
  id: number;
  /** upload: the user sent it in a chat; insurer: CSS sent it to the user. */
  origin: 'upload' | 'insurer';
  filename: string;
  content_type: string;
  size_bytes: number;
  /** The latest chat that asked about it; null when none did or it was deleted. */
  chat_id: string | null;
  chat_title: string | null;
  /** When it was sent, or when it arrived from CSS. */
  created_at: string;
}

/** The logged-in user's documents, the newest first. */
export async function listDocuments(auth: Auth): Promise<StoredDocument[]> {
  const response = await auth.fetch('/documents');
  if (!response.ok) throw new Error(`GET /documents failed with ${response.status}`);
  return (await response.json()) as StoredDocument[];
}

/** Material icon of a document in a list. */
export function documentIcon(document: StoredDocument): string {
  return document.content_type.startsWith('image/') ? 'image' : 'description';
}
