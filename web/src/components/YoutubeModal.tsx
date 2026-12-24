import { useEffect, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, ExternalLink, Flag, Link2, X } from 'lucide-react';
import type { EnrichedEvent } from '../types';
import { buildHighlightShareUrl, copyTextToClipboard } from '../share';

interface Props {
  events: EnrichedEvent[];
  currentIndex: number;
  preferPlayerShareUrl?: boolean;
  isCurrentFlagged?: boolean;
  suspendHotkeys?: boolean;
  onSelectIndex: (idx: number) => void;
  onFlagEvent?: (ev: EnrichedEvent) => void;
  onClose: () => void;
}

export function YoutubeModal({
  events,
  currentIndex,
  preferPlayerShareUrl = false,
  isCurrentFlagged = false,
  suspendHotkeys = false,
  onSelectIndex,
  onFlagEvent,
  onClose,
}: Props) {
  const [copied, setCopied] = useState(false);
  const ev = events[currentIndex];

  useEffect(() => {
    setCopied(false);
  }, [ev?.id, ev?.matchId]);

  useEffect(() => {
    if (suspendHotkeys) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      else if (e.key === 'ArrowLeft' && currentIndex > 0) onSelectIndex(currentIndex - 1);
      else if (e.key === 'ArrowRight' && currentIndex < events.length - 1) onSelectIndex(currentIndex + 1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [currentIndex, events.length, onClose, onSelectIndex, suspendHotkeys]);

  if (!ev) return null;

  const embedUrl = `https://www.youtube.com/embed/${ev.youtubeId}?start=${ev.startAtSec}&autoplay=1&rel=0`;

  const handleCopy = async () => {
    const url = buildHighlightShareUrl(ev, preferPlayerShareUrl);
    const ok = await copyTextToClipboard(url);
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-top">
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>
              {ev.playerName} · {ev.category.toUpperCase()} ({ev.outcome.replace('_', ' ')})
              {ev.isServeReceive ? ' · Serve Receive' : ''}
            </div>
            <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 2 }}>
              {ev.matchTitle} · Set {ev.setNumber} · {ev.timestampLabel}
              {ev.scoreAfter ? ` · Score ${ev.scoreAfter.us}-${ev.scoreAfter.them}` : ''}
            </div>
          </div>
          <button className="modal-btn" onClick={onClose} aria-label="Close video player">
            <X size={16} /> Close
          </button>
        </div>

        <div className="video-ratio">
          <iframe
            key={`${ev.youtubeId}-${ev.id}`}
            src={embedUrl}
            title={`${ev.playerName} highlight at ${ev.timestampLabel}`}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        </div>

        <div className="modal-bottom">
          <div className="modal-note">
            {ev.note || 'Jumping 3 seconds before contact for context.'}
          </div>
          <div className="modal-controls">
            <button
              className="modal-btn"
              disabled={currentIndex <= 0}
              onClick={() => onSelectIndex(currentIndex - 1)}
            >
              <ChevronLeft size={15} /> Prev
            </button>
            <span style={{ alignSelf: 'center', fontSize: 12, color: '#94a3b8' }}>
              {currentIndex + 1} / {events.length}
            </span>
            <button
              className="modal-btn"
              disabled={currentIndex >= events.length - 1}
              onClick={() => onSelectIndex(currentIndex + 1)}
            >
              Next <ChevronRight size={15} />
            </button>
            <button
              className="modal-btn"
              onClick={handleCopy}
              style={copied ? { background: '#059669', borderColor: '#059669' } : undefined}
            >
              {copied ? <Check size={14} /> : <Link2 size={14} />}
              {copied ? 'Copied!' : 'Copy Link'}
            </button>
            {onFlagEvent && (
              <button
                className="modal-btn"
                onClick={() => onFlagEvent(ev)}
                style={
                  isCurrentFlagged
                    ? { background: 'rgba(217, 119, 6, 0.25)', borderColor: '#f59e0b', color: '#fde68a' }
                    : undefined
                }
              >
                <Flag size={14} /> {isCurrentFlagged ? 'Flagged' : 'Flag'}
              </button>
            )}
            <a
              className="modal-btn"
              href={ev.youtubeUrl}
              target="_blank"
              rel="noreferrer"
              style={{ background: '#f97316', borderColor: '#f97316' }}
            >
              YouTube <ExternalLink size={14} />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
