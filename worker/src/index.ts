export interface Env {
  DB: D1Database;
  ADMIN_TOKEN: string;
}

const ALLOWED_ORIGINS = new Set([
  'https://andrewh318.github.io',
  'http://localhost:5173',
  'http://127.0.0.1:5173',
  'http://localhost:4173',
  'http://127.0.0.1:4173',
  'http://127.0.0.1:4174',
]);

const VALID_ISSUE_TYPES = new Set([
  'wrong_player',
  'wrong_outcome',
  'wrong_timestamp',
  'remove_event',
  'other',
]);

const VALID_STATUSES = new Set(['open', 'resolved', 'dismissed']);

function corsHeaders(request: Request): Record<string, string> {
  const origin = request.headers.get('Origin') || '';
  const allowOrigin = ALLOWED_ORIGINS.has(origin) ? origin : 'https://andrewh318.github.io';
  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    Vary: 'Origin',
    'X-Content-Type-Options': 'nosniff',
    'Cache-Control': 'no-store',
  };
}

function jsonResponse(request: Request, body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      ...corsHeaders(request),
    },
  });
}

function isAuthorized(request: Request, env: Env): boolean {
  if (!env.ADMIN_TOKEN) return false;
  const auth = request.headers.get('Authorization') || '';
  const prefix = 'Bearer ';
  if (!auth.startsWith(prefix)) return false;
  const token = auth.slice(prefix.length).trim();
  if (token.length !== env.ADMIN_TOKEN.length) return false;
  let diff = 0;
  for (let i = 0; i < token.length; i++) {
    diff |= token.charCodeAt(i) ^ env.ADMIN_TOKEN.charCodeAt(i);
  }
  return diff === 0;
}

function cleanStr(v: unknown, maxLen: number): string {
  return typeof v === 'string' ? v.trim().slice(0, maxLen) : '';
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders(request) });
    }

    const url = new URL(request.url);
    const path = url.pathname;

    if (path === '/healthz' && request.method === 'GET') {
      return jsonResponse(request, { ok: true });
    }

    // Public: list open flags (lightweight summary for rendering live "Flagged" badges)
    if (path === '/api/flags' && request.method === 'GET') {
      const status = url.searchParams.get('status') || 'open';
      if (!VALID_STATUSES.has(status)) {
        return jsonResponse(request, { error: 'Invalid status filter' }, 400);
      }
      const matchId = url.searchParams.get('matchId');
      const stmt = matchId
        ? env.DB.prepare(
            `SELECT id, match_id AS matchId, set_number AS setNumber, event_id AS eventId,
                    issue_type AS issueType, suggested_player_id AS suggestedPlayerId,
                    status, created_at AS createdAt
             FROM highlight_flags
             WHERE status = ? AND match_id = ?
             ORDER BY created_at DESC LIMIT 200`
          ).bind(status, matchId)
        : env.DB.prepare(
            `SELECT id, match_id AS matchId, set_number AS setNumber, event_id AS eventId,
                    issue_type AS issueType, suggested_player_id AS suggestedPlayerId,
                    status, created_at AS createdAt
             FROM highlight_flags
             WHERE status = ?
             ORDER BY created_at DESC LIMIT 200`
          ).bind(status);

      const { results } = await stmt.all();
      return jsonResponse(request, { flags: results });
    }

    // Public: submit a new teammate flag
    if (path === '/api/flags' && request.method === 'POST') {
      let body: Record<string, unknown>;
      try {
        body = (await request.json()) as Record<string, unknown>;
      } catch {
        return jsonResponse(request, { error: 'Invalid JSON payload' }, 400);
      }

      const matchId = cleanStr(body.matchId, 120);
      const setNumber = Number(body.setNumber);
      const eventId = cleanStr(body.eventId, 64);
      const currentPlayerId = cleanStr(body.currentPlayerId, 48).toLowerCase();
      const currentCategory = cleanStr(body.currentCategory, 32).toLowerCase();
      const currentOutcome = cleanStr(body.currentOutcome, 32).toLowerCase();
      const timestampSec = Number(body.timestampSec);
      const issueType = cleanStr(body.issueType, 32);
      const suggestedPlayerId = cleanStr(body.suggestedPlayerId, 48).toLowerCase() || null;
      const note = cleanStr(body.note, 500);
      const reportedBy = cleanStr(body.reportedBy, 60) || null;

      if (!matchId || !eventId || !Number.isInteger(setNumber) || setNumber < 1 || setNumber > 10) {
        return jsonResponse(request, { error: 'Missing or invalid matchId, setNumber, or eventId' }, 400);
      }
      if (!VALID_ISSUE_TYPES.has(issueType)) {
        return jsonResponse(request, { error: 'Invalid issueType' }, 400);
      }
      if (!note && !suggestedPlayerId && issueType !== 'remove_event') {
        return jsonResponse(request, { error: 'Please include a short note or suggested player' }, 400);
      }
      if (!Number.isFinite(timestampSec) || timestampSec < 0 || timestampSec > 36000) {
        return jsonResponse(request, { error: 'Invalid timestampSec' }, 400);
      }

      // Simple per-event open-flag cap to prevent accidental double-spam
      const existing = await env.DB.prepare(
        `SELECT COUNT(*) AS cnt FROM highlight_flags
         WHERE match_id = ? AND event_id = ? AND status = 'open'`
      )
        .bind(matchId, eventId)
        .first<{ cnt: number }>();

      if ((existing?.cnt ?? 0) >= 5) {
        return jsonResponse(request, { error: 'This play already has multiple open flags awaiting review.' }, 429);
      }

      const res = await env.DB.prepare(
        `INSERT INTO highlight_flags (
           match_id, set_number, event_id, current_player_id, current_category,
           current_outcome, timestamp_sec, issue_type, suggested_player_id, note, reported_by
         ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
         RETURNING id, match_id AS matchId, set_number AS setNumber, event_id AS eventId,
                   issue_type AS issueType, suggested_player_id AS suggestedPlayerId,
                   status, created_at AS createdAt`
      )
        .bind(
          matchId,
          setNumber,
          eventId,
          currentPlayerId,
          currentCategory,
          currentOutcome,
          timestampSec,
          issueType,
          suggestedPlayerId,
          note || `(Flagged as ${issueType})`,
          reportedBy
        )
        .first();

      return jsonResponse(request, { flag: res }, 201);
    }

    // Admin: list full flags (including notes & reporter)
    if (path === '/api/admin/flags' && request.method === 'GET') {
      if (!isAuthorized(request, env)) {
        return jsonResponse(request, { error: 'Unauthorized' }, 401);
      }
      const status = url.searchParams.get('status') || 'open';
      const stmt =
        status === 'all'
          ? env.DB.prepare(
              `SELECT id, match_id AS matchId, set_number AS setNumber, event_id AS eventId,
                      current_player_id AS currentPlayerId, current_category AS currentCategory,
                      current_outcome AS currentOutcome, timestamp_sec AS timestampSec,
                      issue_type AS issueType, suggested_player_id AS suggestedPlayerId,
                      note, reported_by AS reportedBy, status, resolution_note AS resolutionNote,
                      created_at AS createdAt, resolved_at AS resolvedAt
               FROM highlight_flags ORDER BY created_at DESC LIMIT 500`
            )
          : env.DB.prepare(
              `SELECT id, match_id AS matchId, set_number AS setNumber, event_id AS eventId,
                      current_player_id AS currentPlayerId, current_category AS currentCategory,
                      current_outcome AS currentOutcome, timestamp_sec AS timestampSec,
                      issue_type AS issueType, suggested_player_id AS suggestedPlayerId,
                      note, reported_by AS reportedBy, status, resolution_note AS resolutionNote,
                      created_at AS createdAt, resolved_at AS resolvedAt
               FROM highlight_flags WHERE status = ? ORDER BY created_at ASC LIMIT 500`
            ).bind(status);

      const { results } = await stmt.all();
      return jsonResponse(request, { flags: results });
    }

    // Admin: update flag status / resolution note
    const adminMatch = path.match(/^\/api\/admin\/flags\/(\d+)$/);
    if (adminMatch && request.method === 'PATCH') {
      if (!isAuthorized(request, env)) {
        return jsonResponse(request, { error: 'Unauthorized' }, 401);
      }
      const flagId = Number(adminMatch[1]);
      let body: Record<string, unknown>;
      try {
        body = (await request.json()) as Record<string, unknown>;
      } catch {
        return jsonResponse(request, { error: 'Invalid JSON payload' }, 400);
      }
      const status = cleanStr(body.status, 32);
      if (!VALID_STATUSES.has(status)) {
        return jsonResponse(request, { error: 'Invalid status' }, 400);
      }
      const resolutionNote = cleanStr(body.resolutionNote, 500) || null;
      const resolvedAt = status === 'open' ? null : new Date().toISOString();

      const updated = await env.DB.prepare(
        `UPDATE highlight_flags
         SET status = ?, resolution_note = ?, resolved_at = ?
         WHERE id = ?
         RETURNING id, status, resolution_note AS resolutionNote, resolved_at AS resolvedAt`
      )
        .bind(status, resolutionNote, resolvedAt, flagId)
        .first();

      if (!updated) {
        return jsonResponse(request, { error: 'Flag not found' }, 404);
      }
      return jsonResponse(request, { flag: updated });
    }

    if (adminMatch && request.method === 'DELETE') {
      if (!isAuthorized(request, env)) {
        return jsonResponse(request, { error: 'Unauthorized' }, 401);
      }
      const flagId = Number(adminMatch[1]);
      await env.DB.prepare('DELETE FROM highlight_flags WHERE id = ?').bind(flagId).run();
      return jsonResponse(request, { deleted: flagId });
    }

    return jsonResponse(request, { error: 'Not found' }, 404);
  },
};
