import { useMemo, useState } from 'react';
import type { PlayerStatsRow } from '../types';

type TabKey = 'overview' | 'serves' | 'passes' | 'spikes';

interface Props {
  rows: PlayerStatsRow[];
  onSelectPlayer: (playerId: string) => void;
}

function fmtPct(v: number | null): string {
  return v === null ? '—' : `${v.toFixed(0)}%`;
}

export function StatTable({ rows, onSelectPlayer }: Props) {
  const [tab, setTab] = useState<TabKey>('overview');

  const sortedRows = useMemo(() => {
    return [...rows].sort((a, b) => {
      if (tab === 'serves') return b.serves.aces - a.serves.aces || b.serves.in - a.serves.in;
      if (tab === 'passes') return b.passes.good - a.passes.good || b.passes.in - a.passes.in;
      if (tab === 'spikes') return b.spikes.kills - a.spikes.kills || b.spikes.attempts - a.spikes.attempts;
      return b.highlightsCount - a.highlightsCount || b.eventsCount - a.eventsCount;
    });
  }, [rows, tab]);

  return (
    <div>
      <div className="tabs" style={{ marginBottom: 14 }}>
        <button className={`tab-btn ${tab === 'overview' ? 'active' : ''}`} onClick={() => setTab('overview')}>
          All Categories
        </button>
        <button className={`tab-btn ${tab === 'serves' ? 'active' : ''}`} onClick={() => setTab('serves')}>
          Serves
        </button>
        <button className={`tab-btn ${tab === 'passes' ? 'active' : ''}`} onClick={() => setTab('passes')}>
          Passes &amp; Serve Receive
        </button>
        <button className={`tab-btn ${tab === 'spikes' ? 'active' : ''}`} onClick={() => setTab('spikes')}>
          Spikes
        </button>
      </div>

      <div className="table-wrap">
        <table className="stat-table">
          <thead>
            {tab === 'overview' && (
              <tr>
                <th>Player</th>
                <th>Serves In/Att</th>
                <th>Aces</th>
                <th>Passes Good/In/Att</th>
                <th>Serve Rec Good/In/Att</th>
                <th>Spikes Kill/In/Att</th>
                <th>Highlights</th>
              </tr>
            )}
            {tab === 'serves' && (
              <tr>
                <th>Player</th>
                <th>Attempts</th>
                <th>In</th>
                <th>Out / Net</th>
                <th>In %</th>
                <th>Aces</th>
                <th>Ace %</th>
              </tr>
            )}
            {tab === 'passes' && (
              <tr>
                <th>Player</th>
                <th>All Att</th>
                <th>All Good</th>
                <th>All Playable</th>
                <th>All Shanks</th>
                <th>All Good %</th>
                <th>SR Att</th>
                <th>SR Good</th>
                <th>SR Shanks</th>
                <th>SR Good %</th>
              </tr>
            )}
            {tab === 'spikes' && (
              <tr>
                <th>Player</th>
                <th>Attempts</th>
                <th>In</th>
                <th>Kills</th>
                <th>In-Play</th>
                <th>Out / Err</th>
                <th>Blocked</th>
                <th>Kill %</th>
                <th>In %</th>
              </tr>
            )}
          </thead>
          <tbody>
            {sortedRows.map((p) => (
              <tr key={p.playerId}>
                <td>
                  <button
                    className="player-link"
                    style={{ background: 'none', border: 'none', padding: 0 }}
                    onClick={() => onSelectPlayer(p.playerId)}
                  >
                    <span className="avatar">{p.playerName.slice(0, 1).toUpperCase()}</span>
                    <span>{p.playerName}</span>
                  </button>
                </td>

                {tab === 'overview' && (
                  <>
                    <td>
                      <strong>{p.serves.in}</strong>/{p.serves.attempts}{' '}
                      <span style={{ color: '#64748b' }}>({fmtPct(p.serves.inPct)})</span>
                    </td>
                    <td>
                      {p.serves.aces > 0 ? <span className="pill pill-good">{p.serves.aces}</span> : '0'}
                    </td>
                    <td>
                      <strong>{p.passes.good}</strong>/{p.passes.in}/{p.passes.attempts}{' '}
                      {p.passes.shanks > 0 && <span className="pill pill-bad">{p.passes.shanks} sh</span>}
                    </td>
                    <td>
                      <strong>{p.serveReceive.good}</strong>/{p.serveReceive.in}/{p.serveReceive.attempts}{' '}
                      {p.serveReceive.shanks > 0 && (
                        <span className="pill pill-bad">{p.serveReceive.shanks} sh</span>
                      )}
                    </td>
                    <td>
                      <strong>{p.spikes.kills}</strong>/{p.spikes.in}/{p.spikes.attempts}{' '}
                      {p.spikes.out > 0 && <span style={{ color: '#dc2626' }}>({p.spikes.out}E)</span>}
                    </td>
                    <td>
                      <span className="pill pill-blue">{p.highlightsCount}</span>
                    </td>
                  </>
                )}

                {tab === 'serves' && (
                  <>
                    <td>{p.serves.attempts}</td>
                    <td><strong>{p.serves.in}</strong></td>
                    <td style={{ color: p.serves.out > 0 ? '#dc2626' : undefined }}>{p.serves.out}</td>
                    <td>{fmtPct(p.serves.inPct)}</td>
                    <td>
                      {p.serves.aces > 0 ? <span className="pill pill-good">{p.serves.aces}</span> : '0'}
                    </td>
                    <td>{fmtPct(p.serves.acePct)}</td>
                  </>
                )}

                {tab === 'passes' && (
                  <>
                    <td>{p.passes.attempts}</td>
                    <td><span className="pill pill-good">{p.passes.good}</span></td>
                    <td>{p.passes.playable}</td>
                    <td style={{ color: p.passes.shanks > 0 ? '#dc2626' : undefined }}>{p.passes.shanks}</td>
                    <td><strong>{fmtPct(p.passes.goodPct)}</strong></td>
                    <td>{p.serveReceive.attempts}</td>
                    <td><span className="pill pill-blue">{p.serveReceive.good}</span></td>
                    <td style={{ color: p.serveReceive.shanks > 0 ? '#dc2626' : undefined }}>
                      {p.serveReceive.shanks}
                    </td>
                    <td><strong>{fmtPct(p.serveReceive.goodPct)}</strong></td>
                  </>
                )}

                {tab === 'spikes' && (
                  <>
                    <td>{p.spikes.attempts}</td>
                    <td><strong>{p.spikes.in}</strong></td>
                    <td>
                      {p.spikes.kills > 0 ? <span className="pill pill-good">{p.spikes.kills}</span> : '0'}
                    </td>
                    <td>{p.spikes.inPlay}</td>
                    <td style={{ color: p.spikes.out > 0 ? '#dc2626' : undefined }}>{p.spikes.out}</td>
                    <td>{p.spikes.blocked}</td>
                    <td><strong>{fmtPct(p.spikes.killPct)}</strong></td>
                    <td>{fmtPct(p.spikes.inPct)}</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
