import type { EnrichedEvent } from './types';

export function buildHighlightShareUrl(ev: EnrichedEvent, preferPlayerRoute = false): string {
  const base = `${window.location.origin}${window.location.pathname}`;
  if (preferPlayerRoute) {
    return `${base}#/player/${encodeURIComponent(ev.playerId)}?match=${encodeURIComponent(ev.matchId)}&event=${encodeURIComponent(ev.id)}`;
  }
  return `${base}#/match/${encodeURIComponent(ev.matchId)}?event=${encodeURIComponent(ev.id)}`;
}

export async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to legacy textarea copy
  }
  try {
    const el = document.createElement('textarea');
    el.value = text;
    el.setAttribute('readonly', '');
    el.style.position = 'fixed';
    el.style.opacity = '0';
    document.body.appendChild(el);
    el.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(el);
    return ok;
  } catch {
    return false;
  }
}
