import { useEffect, useState } from 'react';
import { CheckCircle2, Flag, X } from 'lucide-react';
import type { EnrichedEvent, PlayerInfo } from '../types';
import { submitFlag, type IssueType, type PublicFlag } from '../flagsApi';

interface Props {
  event: EnrichedEvent;
  players: PlayerInfo[];
  onSubmitted: (flag: PublicFlag) => void;
  onClose: () => void;
}

const ISSUE_OPTIONS: { key: IssueType; label: string }[] = [
  { key: 'wrong_player', label: 'Wrong player' },
  { key: 'wrong_outcome', label: 'Wrong rating / outcome' },
  { key: 'wrong_timestamp', label: 'Wrong timestamp' },
  { key: 'remove_event', label: 'Remove false play' },
  { key: 'other', label: 'Other' },
];

const REPORTER_STORAGE_KEY = 'volley_stats_reporter_name';

export function FlagModal({ event, players, onSubmitted, onClose }: Props) {
  const [issueType, setIssueType] = useState<IssueType>('wrong_player');
  const [suggestedPlayerId, setSuggestedPlayerId] = useState<string>('');
  const [note, setNote] = useState<string>('');
  const [reportedBy, setReportedBy] = useState<string>(() => {
    try {
      return window.localStorage.getItem(REPORTER_STORAGE_KEY) || '';
    } catch {
      return '';
    }
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (issueType === 'wrong_player' && !suggestedPlayerId && !note.trim()) {
      setError('Pick the correct player or add a quick note explaining who it was.');
      return;
    }
    if (issueType !== 'wrong_player' && issueType !== 'remove_event' && !note.trim()) {
      setError('Please add a brief note explaining what was wrong.');
      return;
    }

    setSubmitting(true);
    try {
      if (reportedBy.trim()) {
        try {
          window.localStorage.setItem(REPORTER_STORAGE_KEY, reportedBy.trim());
        } catch {
          // ignore storage errors
        }
      }
      const created = await submitFlag({
        matchId: event.matchId,
        setNumber: event.setNumber,
        eventId: event.id,
        currentPlayerId: event.playerId,
        currentCategory: event.category,
        currentOutcome: event.outcome,
        timestampSec: event.timestampSec,
        issueType,
        suggestedPlayerId: issueType === 'wrong_player' && suggestedPlayerId ? suggestedPlayerId : null,
        note: note.trim(),
        reportedBy: reportedBy.trim() || undefined,
      });
      onSubmitted(created);
      setDone(true);
      window.setTimeout(() => onClose(), 1100);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not submit flag right now.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop flag-backdrop" onClick={onClose}>
      <div className="flag-card" onClick={(e) => e.stopPropagation()}>
        <div className="flag-top">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Flag size={16} color="#f97316" />
            <strong>Flag Highlight Issue</strong>
          </div>
          <button className="flag-close" onClick={onClose} aria-label="Close flag dialog">
            <X size={16} />
          </button>
        </div>

        <div className="flag-summary">
          <div style={{ fontWeight: 700, fontSize: 13 }}>
            Set {event.setNumber} · {event.timestampLabel} · {event.playerName} ·{' '}
            {event.category.toUpperCase()} ({event.outcome.replace('_', ' ')})
            {event.isServeReceive ? ' · Serve Receive' : ''}
          </div>
          {event.note && <div style={{ fontSize: 12, color: '#64748b', marginTop: 3 }}>{event.note}</div>}
        </div>

        {done ? (
          <div className="flag-success">
            <CheckCircle2 size={32} color="#059669" />
            <div style={{ fontWeight: 700, fontSize: 15 }}>Flag submitted!</div>
            <div style={{ fontSize: 13, color: '#64748b' }}>
              Queued for video verification and stat correction.
            </div>
          </div>
        ) : (
          <form className="flag-form" onSubmit={handleSubmit}>
            <div>
              <label className="flag-label">What&apos;s wrong?</label>
              <div className="tabs">
                {ISSUE_OPTIONS.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    className={`tab-btn ${issueType === opt.key ? 'active' : ''}`}
                    onClick={() => setIssueType(opt.key)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {issueType === 'wrong_player' && (
              <div>
                <label className="flag-label">Who was it actually? (optional)</label>
                <div className="tabs">
                  {players
                    .filter((p) => p.id !== event.playerId)
                    .map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        className={`tab-btn ${suggestedPlayerId === p.id ? 'active' : ''}`}
                        onClick={() => setSuggestedPlayerId((prev) => (prev === p.id ? '' : p.id))}
                      >
                        {p.name}
                      </button>
                    ))}
                </div>
              </div>
            )}

            <div>
              <label className="flag-label" htmlFor="flag-note">
                What actually happened?
              </label>
              <textarea
                id="flag-note"
                className="flag-textarea"
                rows={3}
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={
                  issueType === 'wrong_player'
                    ? 'e.g. That was Jenny passing in center, Erica (#12) was standing right next to her'
                    : issueType === 'wrong_outcome'
                      ? 'e.g. Setter had to sprint back, so this should be Playable instead of Good'
                      : 'Add a quick note so we can verify it on video...'
                }
              />
            </div>

            <div>
              <label className="flag-label" htmlFor="flag-reporter">
                Your name (optional)
              </label>
              <input
                id="flag-reporter"
                className="flag-input"
                type="text"
                maxLength={60}
                value={reportedBy}
                onChange={(e) => setReportedBy(e.target.value)}
                placeholder="e.g. Kevin"
              />
            </div>

            {error && <div className="flag-error">{error}</div>}

            <div className="flag-actions">
              <button type="button" className="btn-yt" onClick={onClose} disabled={submitting}>
                Cancel
              </button>
              <button type="submit" className="btn-play" disabled={submitting}>
                <Flag size={13} /> {submitting ? 'Submitting...' : 'Submit Flag'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
