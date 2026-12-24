import { useMemo, useState } from 'react';
import { Check, ExternalLink, Flag, Link2, Play, Sparkles } from 'lucide-react';
import type { EnrichedEvent, PlayerInfo } from '../types';
import { buildHighlightShareUrl, copyTextToClipboard } from '../share';
import { flagKey, type PublicFlag } from '../flagsApi';

interface Props {
  events: EnrichedEvent[];
  players?: PlayerInfo[];
  hidePlayerFilter?: boolean;
  openFlagsByKey?: Record<string, PublicFlag[]>;
  onPlayQueue: (queue: EnrichedEvent[], startIndex: number) => void;
  onFlagEvent?: (ev: EnrichedEvent) => void;
  onSelectPlayer?: (playerId: string) => void;
}

type CategoryFilter = 'all' | 'serve' | 'serve_receive' | 'pass' | 'spike';

function badgeForEvent(ev: EnrichedEvent): { label: string; cls: string } {
  if (ev.category === 'serve') {
    if (ev.outcome === 'ace') return { label: 'ACE', cls: 'pill-good' };
    if (ev.outcome === 'in_play') return { label: 'SERVE IN', cls: 'pill-blue' };
    return { label: `SERVE ${ev.errorDetail ? ev.errorDetail.toUpperCase() : 'ERR'}`, cls: 'pill-bad' };
  }
  if (ev.category === 'pass') {
    const prefix = ev.isServeReceive ? 'SR' : 'PASS';
    if (ev.outcome === 'good') return { label: `${prefix} GOOD`, cls: 'pill-good' };
    if (ev.outcome === 'playable') return { label: `${prefix} PLAYABLE`, cls: 'pill-warn' };
    return { label: `${prefix} SHANK`, cls: 'pill-bad' };
  }
  if (ev.category === 'spike') {
    if (ev.outcome === 'kill') return { label: 'KILL', cls: 'pill-good' };
    if (ev.outcome === 'in_play') return { label: 'SPIKE IN', cls: 'pill-blue' };
    return {
      label: ev.errorDetail === 'blocked' ? 'BLOCKED' : `SPIKE ${ev.errorDetail ? ev.errorDetail.toUpperCase() : 'ERR'}`,
      cls: 'pill-bad',
    };
  }
  if (ev.category === 'block') {
    return { label: ev.outcome === 'stuff' ? 'STUFF BLOCK' : 'BLOCK', cls: 'pill-good' };
  }
  return { label: `${ev.category.toUpperCase()} ${ev.outcome.toUpperCase()}`, cls: 'pill-neutral' };
}

export function HighlightLog({
  events,
  players,
  hidePlayerFilter = false,
  openFlagsByKey = {},
  onPlayQueue,
  onFlagEvent,
  onSelectPlayer,
}: Props) {
  const [highlightsOnly, setHighlightsOnly] = useState(true);
  const [catFilter, setCatFilter] = useState<CategoryFilter>('all');
  const [playerFilter, setPlayerFilter] = useState<string>('all');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const handleCopy = async (ev: EnrichedEvent, rowKey: string) => {
    const url = buildHighlightShareUrl(ev, hidePlayerFilter);
    const ok = await copyTextToClipboard(url);
    if (ok) {
      setCopiedKey(rowKey);
      window.setTimeout(() => {
        setCopiedKey((prev) => (prev === rowKey ? null : prev));
      }, 2000);
    }
  };

  const filtered = useMemo(() => {
    return events.filter((ev) => {
      if (highlightsOnly && !ev.isHighlight) return false;
      if (playerFilter !== 'all' && ev.playerId !== playerFilter) return false;
      if (catFilter === 'serve' && ev.category !== 'serve') return false;
      if (catFilter === 'serve_receive' && !(ev.category === 'pass' && ev.isServeReceive)) return false;
      if (catFilter === 'pass' && ev.category !== 'pass') return false;
      if (catFilter === 'spike' && ev.category !== 'spike') return false;
      return true;
    });
  }, [events, highlightsOnly, catFilter, playerFilter]);

  return (
    <div>
      <div className="filter-bar">
        <button
          className={`tab-btn ${highlightsOnly ? 'active' : ''}`}
          onClick={() => setHighlightsOnly(true)}
        >
          <Sparkles size={13} style={{ marginRight: 4, verticalAlign: '-2px' }} />
          Highlights ({events.filter((e) => e.isHighlight).length})
        </button>
        <button
          className={`tab-btn ${!highlightsOnly ? 'active' : ''}`}
          onClick={() => setHighlightsOnly(false)}
        >
          All Events ({events.length})
        </button>

        <div style={{ width: 1, height: 22, background: '#e2e8f0', margin: '0 2px' }} />

        {(['all', 'serve', 'serve_receive', 'pass', 'spike'] as CategoryFilter[]).map((key) => (
          <button
            key={key}
            className={`tab-btn ${catFilter === key ? 'active' : ''}`}
            onClick={() => setCatFilter(key)}
          >
            {key === 'all'
              ? 'All Plays'
              : key === 'serve'
                ? 'Serves'
                : key === 'serve_receive'
                  ? 'Serve Receive'
                  : key === 'pass'
                    ? 'All Passes'
                    : 'Spikes'}
          </button>
        ))}

        {!hidePlayerFilter && players && players.length > 0 && (
          <select
            className="select-input"
            value={playerFilter}
            onChange={(e) => setPlayerFilter(e.target.value)}
            aria-label="Filter by player"
          >
            <option value="all">All Players</option>
            {players.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        )}

        {filtered.length > 0 && (
          <button
            className="btn-play"
            style={{ marginLeft: 'auto' }}
            onClick={() => onPlayQueue(filtered, 0)}
          >
            <Play size={13} /> Watch Reel ({filtered.length})
          </button>
        )}
      </div>

      {filtered.length === 0 ? (
        <div style={{ padding: '24px 12px', textAlign: 'center', color: '#64748b', fontSize: 14 }}>
          No matching plays for this filter. Try switching to <strong>All Events</strong>.
        </div>
      ) : (
        <div className="highlight-list">
          {filtered.map((ev, idx) => {
            const badge = badgeForEvent(ev);
            const rowKey = `${ev.id}-${ev.matchId}-${ev.setNumber}`;
            const isCopied = copiedKey === rowKey;
            const flagsForRow = openFlagsByKey[flagKey(ev.matchId, ev.id)] || [];
            const isFlagged = flagsForRow.length > 0;
            return (
              <div className="highlight-row" key={rowKey}>
                <div className="time-chip">{ev.timestampLabel}</div>

                <div>
                  <div className="hl-meta">
                    <span className={`pill ${badge.cls}`}>{badge.label}</span>
                    {onSelectPlayer ? (
                      <button
                        style={{
                          background: 'none',
                          border: 'none',
                          padding: 0,
                          fontWeight: 700,
                          fontSize: 14,
                          color: '#0f172a',
                        }}
                        onClick={() => onSelectPlayer(ev.playerId)}
                      >
                        {ev.playerName}
                      </button>
                    ) : (
                      <strong style={{ fontSize: 14 }}>{ev.playerName}</strong>
                    )}
                    <span className="pill pill-neutral">
                      {ev.matchTitle} · Set {ev.setNumber}
                      {ev.scoreAfter ? ` · ${ev.scoreAfter.us}-${ev.scoreAfter.them}` : ''}
                    </span>
                    {isFlagged && (
                      <span
                        className="pill pill-warn"
                        title={`Flagged for review (${flagsForRow.map((f) => f.issueType.replace('_', ' ')).join(', ')})`}
                      >
                        <Flag size={10} /> Flagged{flagsForRow.length > 1 ? ` (${flagsForRow.length})` : ''}
                      </span>
                    )}
                    {ev.confidence === 'low' && (
                      <span className="pill pill-warn" title="Flagged as lower visual confidence">
                        Review?
                      </span>
                    )}
                  </div>
                  <div className="hl-note">{ev.note}</div>
                </div>

                <div className="hl-actions">
                  <button className="btn-play" onClick={() => onPlayQueue(filtered, idx)}>
                    <Play size={12} /> Watch
                  </button>
                  <button
                    className={`btn-yt ${isCopied ? 'btn-copied' : ''}`}
                    onClick={() => handleCopy(ev, rowKey)}
                    title="Copy shareable link to this highlight"
                  >
                    {isCopied ? <Check size={12} /> : <Link2 size={12} />}
                    {isCopied ? 'Copied!' : 'Copy Link'}
                  </button>
                  {onFlagEvent && (
                    <button
                      className={`btn-yt ${isFlagged ? 'btn-flagged' : ''}`}
                      onClick={() => onFlagEvent(ev)}
                      title="Report an issue with this highlight"
                    >
                      <Flag size={12} /> Flag
                    </button>
                  )}
                  <a className="btn-yt" href={ev.youtubeUrl} target="_blank" rel="noreferrer">
                    YouTube <ExternalLink size={12} />
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
