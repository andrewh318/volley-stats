import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Calendar, ExternalLink, Film, Trophy, Users } from 'lucide-react';
import rawData from './generated/dashboard-data.json';
import type { CompiledMatch, DashboardData, EnrichedEvent, PlayerStatsRow } from './types';
import { StatTable } from './components/StatTable';
import { HighlightLog } from './components/HighlightLog';
import { YoutubeModal } from './components/YoutubeModal';
import { FlagModal } from './components/FlagModal';
import { fetchOpenFlags, flagKey, type PublicFlag } from './flagsApi';

const data = rawData as unknown as DashboardData;

type Route =
  | { view: 'season'; eventId?: string; matchHint?: string }
  | { view: 'match'; matchId: string; eventId?: string }
  | { view: 'player'; playerId: string; eventId?: string; matchHint?: string };

function parseHash(): Route {
  const raw = window.location.hash.replace(/^#\/?/, '');
  const [pathPart, queryPart] = raw.split('?');
  const params = new URLSearchParams(queryPart || '');
  const eventId = params.get('event') || undefined;
  const matchHint = params.get('match') || undefined;

  if (pathPart.startsWith('match/')) {
    return { view: 'match', matchId: decodeURIComponent(pathPart.slice(6)), eventId };
  }
  if (pathPart.startsWith('player/')) {
    return { view: 'player', playerId: decodeURIComponent(pathPart.slice(7)), eventId, matchHint };
  }
  return { view: 'season', eventId, matchHint };
}

function baseHashForRoute(route: Route): string {
  if (route.view === 'season') return '#/';
  if (route.view === 'match') return `#/match/${encodeURIComponent(route.matchId)}`;
  return `#/player/${encodeURIComponent(route.playerId)}`;
}

function setEventInHash(route: Route, ev: EnrichedEvent | null) {
  const base = baseHashForRoute(route);
  if (!ev) {
    window.history.replaceState(null, '', base);
    return;
  }
  const suffix =
    route.view === 'player'
      ? `?match=${encodeURIComponent(ev.matchId)}&event=${encodeURIComponent(ev.id)}`
      : `?event=${encodeURIComponent(ev.id)}`;
  window.history.replaceState(null, '', `${base}${suffix}`);
}

function resolveDeepLinkQueue(route: Route): { queue: EnrichedEvent[]; index: number } | null {
  if (!route.eventId) return null;
  let pool: EnrichedEvent[] = data.allEvents;
  if (route.view === 'match') {
    const m = data.matches.find((x) => x.matchId === route.matchId);
    if (m) pool = m.events;
  } else if (route.view === 'player') {
    pool = data.allEvents.filter((e) => e.playerId === route.playerId);
  }

  const matchCheck = (e: EnrichedEvent) =>
    e.id === route.eventId &&
    (route.view === 'match'
      ? e.matchId === route.matchId
      : route.matchHint
        ? e.matchId === route.matchHint
        : true);

  const found = pool.find(matchCheck) || data.allEvents.find((e) => e.id === route.eventId);
  if (!found) return null;

  const preferredPool = found.isHighlight ? pool.filter((e) => e.isHighlight) : pool;
  const idx = preferredPool.findIndex((e) => e.id === found.id && e.matchId === found.matchId);
  if (idx >= 0) return { queue: preferredPool, index: idx };

  const fallbackIdx = pool.findIndex((e) => e.id === found.id && e.matchId === found.matchId);
  return fallbackIdx >= 0 ? { queue: pool, index: fallbackIdx } : { queue: [found], index: 0 };
}

function navigate(route: Route) {
  window.location.hash = baseHashForRoute(route);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function teamTotals(rows: PlayerStatsRow[]) {
  let svIn = 0, svAtt = 0, svAce = 0;
  let psGood = 0, psIn = 0, psAtt = 0;
  let spKill = 0, spAtt = 0;
  for (const r of rows) {
    svIn += r.serves.in; svAtt += r.serves.attempts; svAce += r.serves.aces;
    psGood += r.passes.good; psIn += r.passes.in; psAtt += r.passes.attempts;
    spKill += r.spikes.kills; spAtt += r.spikes.attempts;
  }
  return {
    serveInPct: svAtt ? Math.round((svIn / svAtt) * 100) : null,
    svAce,
    svIn,
    svAtt,
    passGoodPct: psAtt ? Math.round((psGood / psAtt) * 100) : null,
    psGood,
    psIn,
    psAtt,
    killPct: spAtt ? Math.round((spKill / spAtt) * 100) : null,
    spKill,
    spAtt,
  };
}

function BreakdownCard({
  title,
  goodLabel,
  good,
  midLabel,
  mid,
  badLabel,
  bad,
  total,
}: {
  title: string;
  goodLabel: string;
  good: number;
  midLabel: string;
  mid: number;
  badLabel: string;
  bad: number;
  total: number;
}) {
  const gPct = total ? (good / total) * 100 : 0;
  const mPct = total ? (mid / total) * 100 : 0;
  const bPct = total ? (bad / total) * 100 : 0;
  return (
    <div className="kpi-card">
      <div className="kpi-label">{title}</div>
      <div className="kpi-value" style={{ fontSize: 22 }}>
        {total} <span style={{ fontSize: 13, fontWeight: 600, color: '#64748b' }}>attempts</span>
      </div>
      <div className="bar-track">
        {gPct > 0 && <div className="bar-seg-good" style={{ width: `${gPct}%` }} />}
        {mPct > 0 && <div className="bar-seg-warn" style={{ width: `${mPct}%` }} />}
        {bPct > 0 && <div className="bar-seg-bad" style={{ width: `${bPct}%` }} />}
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#475569' }}>
        <span><strong style={{ color: '#059669' }}>{good}</strong> {goodLabel}</span>
        <span><strong style={{ color: '#d97706' }}>{mid}</strong> {midLabel}</span>
        <span><strong style={{ color: '#dc2626' }}>{bad}</strong> {badLabel}</span>
      </div>
    </div>
  );
}

export function App() {
  const [route, setRoute] = useState<Route>(parseHash);
  const [playerModal, setPlayerModal] = useState<{ queue: EnrichedEvent[]; index: number } | null>(() =>
    resolveDeepLinkQueue(parseHash())
  );
  const [flaggingEvent, setFlaggingEvent] = useState<EnrichedEvent | null>(null);
  const [openFlags, setOpenFlags] = useState<PublicFlag[]>([]);
  const [selectedSetNum, setSelectedSetNum] = useState<number | 'all'>('all');

  useEffect(() => {
    fetchOpenFlags()
      .then((flags) => setOpenFlags(flags))
      .catch(() => {
        // Non-blocking: dashboard works offline/without flags API
      });
  }, []);

  const openFlagsByKey = useMemo(() => {
    const map: Record<string, PublicFlag[]> = {};
    for (const f of openFlags) {
      const k = flagKey(f.matchId, f.eventId);
      if (!map[k]) map[k] = [];
      map[k].push(f);
    }
    return map;
  }, [openFlags]);

  useEffect(() => {
    const onHash = () => {
      const next = parseHash();
      setRoute(next);
      setSelectedSetNum('all');
      const deep = resolveDeepLinkQueue(next);
      setPlayerModal(deep);
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const totals = useMemo(() => teamTotals(data.seasonPlayerStats), []);

  const activeMatch: CompiledMatch | undefined =
    route.view === 'match' ? data.matches.find((m) => m.matchId === route.matchId) : undefined;

  const activePlayerStats: PlayerStatsRow | undefined =
    route.view === 'player'
      ? data.seasonPlayerStats.find((p) => p.playerId === route.playerId)
      : undefined;

  const activePlayerEvents = useMemo(() => {
    if (route.view !== 'player') return [];
    return data.allEvents.filter((e) => e.playerId === route.playerId);
  }, [route]);

  const openPlayer = (playerId: string) => navigate({ view: 'player', playerId });
  const openMatch = (matchId: string) => navigate({ view: 'match', matchId });
  const openQueue = (queue: EnrichedEvent[], index: number) => {
    setPlayerModal({ queue, index });
    setEventInHash(route, queue[index] ?? null);
  };
  const selectModalIndex = (idx: number) => {
    if (!playerModal) return;
    setPlayerModal({ ...playerModal, index: idx });
    setEventInHash(route, playerModal.queue[idx] ?? null);
  };
  const closeModal = () => {
    setPlayerModal(null);
    setEventInHash(route, null);
  };

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <a
            href="#/"
            className="brand"
            onClick={(e) => {
              e.preventDefault();
              navigate({ view: 'season' });
            }}
          >
            <div className="brand-badge">V</div>
            <div>
              <h1>{data.team.teamName}</h1>
              <span>{data.team.seasonName} · Match Stats &amp; Highlights</span>
            </div>
          </a>

          <nav className="nav-pills">
            <button
              className={`nav-pill ${route.view === 'season' ? 'active' : ''}`}
              onClick={() => navigate({ view: 'season' })}
            >
              Season Overview
            </button>
            {data.matches[0] && (
              <button
                className={`nav-pill ${route.view === 'match' ? 'active' : ''}`}
                onClick={() => openMatch(data.matches[0].matchId)}
              >
                Latest Match
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="container">
        {route.view === 'season' && (
          <>
            <section className="kpi-grid">
              <div className="kpi-card">
                <div className="kpi-label">Sets Record</div>
                <div className="kpi-value">
                  {data.summary.setsWon}–{data.summary.setsLost}
                </div>
                <div className="kpi-foot">{data.summary.matchesPlayed} match(es) logged</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Team Serve In %</div>
                <div className="kpi-value">{totals.serveInPct !== null ? `${totals.serveInPct}%` : '—'}</div>
                <div className="kpi-foot">
                  {totals.svIn}/{totals.svAtt} in · {totals.svAce} aces
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Good Pass Rate</div>
                <div className="kpi-value">{totals.passGoodPct !== null ? `${totals.passGoodPct}%` : '—'}</div>
                <div className="kpi-foot">
                  {totals.psGood} good · {totals.psIn}/{totals.psAtt} playable+
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Spike Kill Rate</div>
                <div className="kpi-value">{totals.killPct !== null ? `${totals.killPct}%` : '—'}</div>
                <div className="kpi-foot">
                  {totals.spKill} kills on {totals.spAtt} attacks
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Clipped Highlights</div>
                <div className="kpi-value">{data.summary.totalHighlights}</div>
                <div className="kpi-foot">{data.summary.totalEvents} total tracked plays</div>
              </div>
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">
                    <Trophy size={18} color="#f97316" /> Season Player Stat Sheet
                  </h2>
                  <p className="card-sub">Click any player to open their full breakdown and YouTube highlight reel.</p>
                </div>
              </div>
              <StatTable rows={data.seasonPlayerStats} onSelectPlayer={openPlayer} />
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">
                    <Calendar size={18} color="#2563eb" /> Matches
                  </h2>
                  <p className="card-sub">Select a match for set-by-set stat sheets and game film timestamps.</p>
                </div>
              </div>
              <div className="match-grid">
                {data.matches.map((m) => (
                  <div className="match-card" key={m.matchId} onClick={() => openMatch(m.matchId)}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: 16 }}>{m.title}</strong>
                      <span className="pill pill-blue">{m.date}</span>
                    </div>
                    <div style={{ fontSize: 13, color: '#475569' }}>
                      vs <strong>{m.opponent}</strong> · Sets {m.setsWon}–{m.setsLost}
                    </div>
                    <div className="set-chips">
                      {m.sets.map((s) => (
                        <span
                          key={s.setNumber}
                          className={`pill ${s.finalScore.us >= s.finalScore.them ? 'pill-good' : 'pill-warn'}`}
                        >
                          Set {s.setNumber}: {s.finalScore.us}–{s.finalScore.them}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">
                    <Film size={18} color="#f97316" /> Team Highlights &amp; Play Log
                  </h2>
                  <p className="card-sub">Jump directly to any play in the YouTube video (3-second lead-in).</p>
                </div>
              </div>
              <HighlightLog
                events={data.allEvents}
                players={data.team.players}
                openFlagsByKey={openFlagsByKey}
                onPlayQueue={openQueue}
                onFlagEvent={setFlaggingEvent}
                onSelectPlayer={openPlayer}
              />
            </section>
          </>
        )}

        {route.view === 'match' && activeMatch && (
          <>
            <button className="back-btn" onClick={() => navigate({ view: 'season' })}>
              <ArrowLeft size={15} /> Back to Season Overview
            </button>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title" style={{ fontSize: 22 }}>
                    {activeMatch.title.toLowerCase().includes(activeMatch.opponent.toLowerCase())
                      ? activeMatch.title
                      : `${activeMatch.title} · vs ${activeMatch.opponent}`}
                  </h2>
                  <p className="card-sub">
                    {activeMatch.date} · {activeMatch.sets.length} set(s) analyzed
                  </p>
                </div>
                <div className="tabs">
                  <button
                    className={`tab-btn ${selectedSetNum === 'all' ? 'active' : ''}`}
                    onClick={() => setSelectedSetNum('all')}
                  >
                    All Sets
                  </button>
                  {activeMatch.sets.map((s) => (
                    <button
                      key={s.setNumber}
                      className={`tab-btn ${selectedSetNum === s.setNumber ? 'active' : ''}`}
                      onClick={() => setSelectedSetNum(s.setNumber)}
                    >
                      Set {s.setNumber} ({s.finalScore.us}–{s.finalScore.them})
                    </button>
                  ))}
                </div>
              </div>

              {Object.keys(activeMatch.outfits || {}).length > 0 && (
                <div style={{ marginBottom: 14 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#64748b', marginBottom: 6 }}>
                    MATCH OUTFIT GUIDE
                  </div>
                  <div className="outfit-chips">
                    {Object.entries(activeMatch.outfits).map(([pid, desc]) => {
                      const p = data.team.players.find((x) => x.id === pid);
                      return (
                        <button
                          key={pid}
                          className="outfit-chip"
                          onClick={() => openPlayer(pid)}
                          style={{ cursor: 'pointer' }}
                        >
                          <strong>{p ? p.name : pid}</strong>: {desc}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {selectedSetNum !== 'all' && (() => {
                const s = activeMatch.sets.find((x) => x.setNumber === selectedSetNum);
                if (!s) return null;
                return (
                  <div style={{ marginBottom: 14 }}>
                    <a
                      className="btn-yt"
                      href={`https://www.youtube.com/watch?v=${s.youtubeId}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Watch Full Set {s.setNumber} on YouTube <ExternalLink size={13} />
                    </a>
                  </div>
                );
              })()}

              <StatTable
                rows={
                  selectedSetNum === 'all'
                    ? activeMatch.playerStats
                    : activeMatch.sets.find((s) => s.setNumber === selectedSetNum)?.playerStats || []
                }
                onSelectPlayer={openPlayer}
              />
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">
                    <Film size={18} color="#f97316" /> Match Play Log &amp; Highlights
                  </h2>
                  <p className="card-sub">Filter by player or play type, or switch to All Events to review errors.</p>
                </div>
              </div>
              <HighlightLog
                events={
                  selectedSetNum === 'all'
                    ? activeMatch.events
                    : activeMatch.sets.find((s) => s.setNumber === selectedSetNum)?.events || []
                }
                players={data.team.players}
                openFlagsByKey={openFlagsByKey}
                onPlayQueue={openQueue}
                onFlagEvent={setFlaggingEvent}
                onSelectPlayer={openPlayer}
              />
            </section>
          </>
        )}

        {route.view === 'player' && activePlayerStats && (
          <>
            <button className="back-btn" onClick={() => navigate({ view: 'season' })}>
              <ArrowLeft size={15} /> Back to Season Overview
            </button>

            <section className="card">
              <div className="card-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                  <div className="avatar" style={{ width: 48, height: 48, fontSize: 20 }}>
                    {activePlayerStats.playerName.slice(0, 1).toUpperCase()}
                  </div>
                  <div>
                    <h2 className="card-title" style={{ fontSize: 24 }}>
                      {activePlayerStats.playerName}
                    </h2>
                    <p className="card-sub">
                      {activePlayerStats.highlightsCount} highlights · {activePlayerStats.eventsCount} tracked plays across{' '}
                      {data.summary.matchesPlayed} match(es)
                    </p>
                  </div>
                </div>
                <div className="tabs">
                  {data.team.players.map((p) => (
                    <button
                      key={p.id}
                      className={`tab-btn ${p.id === activePlayerStats.playerId ? 'active' : ''}`}
                      onClick={() => openPlayer(p.id)}
                    >
                      {p.name}
                    </button>
                  ))}
                </div>
              </div>

              <div className="breakdown-grid">
                <BreakdownCard
                  title="Serves"
                  goodLabel="Aces"
                  good={activePlayerStats.serves.aces}
                  midLabel="In-Play"
                  mid={activePlayerStats.serves.inPlay}
                  badLabel="Out/Net"
                  bad={activePlayerStats.serves.out}
                  total={activePlayerStats.serves.attempts}
                />
                <BreakdownCard
                  title="All Passes"
                  goodLabel="Good"
                  good={activePlayerStats.passes.good}
                  midLabel="Playable"
                  mid={activePlayerStats.passes.playable}
                  badLabel="Shanks"
                  bad={activePlayerStats.passes.shanks}
                  total={activePlayerStats.passes.attempts}
                />
                <BreakdownCard
                  title="Serve Receive (Subset)"
                  goodLabel="Good"
                  good={activePlayerStats.serveReceive.good}
                  midLabel="Playable"
                  mid={activePlayerStats.serveReceive.playable}
                  badLabel="Shanks"
                  bad={activePlayerStats.serveReceive.shanks}
                  total={activePlayerStats.serveReceive.attempts}
                />
                <BreakdownCard
                  title="Spikes / Attacks"
                  goodLabel="Kills"
                  good={activePlayerStats.spikes.kills}
                  midLabel="In-Play"
                  mid={activePlayerStats.spikes.inPlay}
                  badLabel="Out/Blk"
                  bad={activePlayerStats.spikes.out}
                  total={activePlayerStats.spikes.attempts}
                />
              </div>
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">
                    <Users size={18} color="#f97316" /> {activePlayerStats.playerName}&apos;s Highlight Log
                  </h2>
                  <p className="card-sub">
                    Click Watch to play inline or YouTube to jump straight to the timestamp in the YouTube app.
                  </p>
                </div>
              </div>
              <HighlightLog
                events={activePlayerEvents}
                hidePlayerFilter
                openFlagsByKey={openFlagsByKey}
                onPlayQueue={openQueue}
                onFlagEvent={setFlaggingEvent}
              />
            </section>
          </>
        )}
      </main>

      {playerModal && (
        <YoutubeModal
          events={playerModal.queue}
          currentIndex={playerModal.index}
          preferPlayerShareUrl={route.view === 'player'}
          isCurrentFlagged={
            !!playerModal.queue[playerModal.index] &&
            (openFlagsByKey[
              flagKey(playerModal.queue[playerModal.index].matchId, playerModal.queue[playerModal.index].id)
            ]?.length || 0) > 0
          }
          suspendHotkeys={flaggingEvent !== null}
          onSelectIndex={selectModalIndex}
          onFlagEvent={setFlaggingEvent}
          onClose={closeModal}
        />
      )}

      {flaggingEvent && (
        <FlagModal
          event={flaggingEvent}
          players={data.team.players}
          onSubmitted={(created) => setOpenFlags((prev) => [created, ...prev])}
          onClose={() => setFlaggingEvent(null)}
        />
      )}
    </div>
  );
}
