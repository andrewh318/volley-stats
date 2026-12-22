export interface Score {
  us: number;
  them: number;
}

export interface PlayerInfo {
  id: string;
  name: string;
  defaultNote?: string;
}

export interface TeamInfo {
  teamName: string;
  seasonName: string;
  players: PlayerInfo[];
}

export interface ServeStats {
  attempts: number;
  in: number;
  inPlay: number;
  out: number;
  aces: number;
  inPct: number | null;
  acePct: number | null;
}

export interface PassStats {
  attempts: number;
  in: number;
  good: number;
  playable: number;
  shanks: number;
  inPct: number | null;
  goodPct: number | null;
}

export interface SpikeStats {
  attempts: number;
  in: number;
  inPlay: number;
  out: number;
  kills: number;
  blocked: number;
  inPct: number | null;
  killPct: number | null;
}

export interface PlayerStatsRow {
  playerId: string;
  playerName: string;
  serves: ServeStats;
  passes: PassStats;
  serveReceive: PassStats;
  spikes: SpikeStats;
  highlightsCount: number;
  eventsCount: number;
}

export interface EnrichedEvent {
  id: string;
  timestampSec: number;
  playerId: string;
  playerName: string;
  category: 'serve' | 'pass' | 'spike' | 'block' | 'set' | string;
  outcome: string;
  errorDetail?: string | null;
  isServeReceive: boolean;
  isHighlight: boolean;
  confidence: string;
  note: string;
  matchId: string;
  matchTitle: string;
  matchDate: string;
  opponent: string;
  setNumber: number;
  rallyNumber: number;
  pointWinner?: string;
  scoreAfter?: Score | null;
  youtubeId: string;
  timestampLabel: string;
  startAtSec: number;
  youtubeUrl: string;
}

export interface CompiledSet {
  setNumber: number;
  youtubeId: string;
  youtubeTitle: string;
  durationSec: number;
  ourCourtSide: string;
  finalScore: Score;
  ralliesCount: number;
  playerStats: PlayerStatsRow[];
  events: EnrichedEvent[];
}

export interface CompiledMatch {
  matchId: string;
  date: string;
  title: string;
  opponent: string;
  outfits: Record<string, string>;
  notes?: string;
  setsWon: number;
  setsLost: number;
  sets: CompiledSet[];
  playerStats: PlayerStatsRow[];
  events: EnrichedEvent[];
}

export interface DashboardData {
  team: TeamInfo;
  summary: {
    matchesPlayed: number;
    setsWon: number;
    setsLost: number;
    totalEvents: number;
    totalHighlights: number;
  };
  seasonPlayerStats: PlayerStatsRow[];
  matches: CompiledMatch[];
  allEvents: EnrichedEvent[];
}
