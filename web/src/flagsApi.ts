export type IssueType = 'wrong_player' | 'wrong_outcome' | 'wrong_timestamp' | 'remove_event' | 'other';

export interface PublicFlag {
  id: number;
  matchId: string;
  setNumber: number;
  eventId: string;
  issueType: IssueType;
  suggestedPlayerId?: string | null;
  status: 'open' | 'resolved' | 'dismissed';
  createdAt: string;
}

export interface SubmitFlagPayload {
  matchId: string;
  setNumber: number;
  eventId: string;
  currentPlayerId: string;
  currentCategory: string;
  currentOutcome: string;
  timestampSec: number;
  issueType: IssueType;
  suggestedPlayerId?: string | null;
  note: string;
  reportedBy?: string;
}

const API_BASE =
  (import.meta.env.VITE_FLAGS_API_URL as string | undefined) ||
  'https://volley-stats-flags.andrewzyhu.workers.dev';

export function flagKey(matchId: string, eventId: string): string {
  return `${matchId}:${eventId}`;
}

export async function fetchOpenFlags(): Promise<PublicFlag[]> {
  const res = await fetch(`${API_BASE}/api/flags?status=open`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch flags (${res.status})`);
  }
  const data = (await res.json()) as { flags?: PublicFlag[] };
  return data.flags || [];
}

export async function submitFlag(payload: SubmitFlagPayload): Promise<PublicFlag> {
  const res = await fetch(`${API_BASE}/api/flags`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = (await res.json()) as { flag?: PublicFlag; error?: string };
  if (!res.ok || !data.flag) {
    throw new Error(data.error || `Failed to submit flag (${res.status})`);
  }
  return data.flag;
}
