import { ChevronLeft, ChevronRight, ExternalLink, X } from 'lucide-react';
import type { EnrichedEvent } from '../types';

interface Props {
  events: EnrichedEvent[];
  currentIndex: number;
  onSelectIndex: (idx: number) => void;
  onClose: () => void;
}

export function YoutubeModal({ events, currentIndex, onSelectIndex, onClose }: Props) {
  const ev = events[currentIndex];
  if (!ev) return null;

  const embedUrl = `https://www.youtube.com/embed/${ev.youtubeId}?start=${ev.startAtSec}&autoplay=1&rel=0`;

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
          <div style={{ fontSize: 13, color: '#cbd5e1', maxWidth: 460 }}>
            {ev.note || 'Jumping 3 seconds before contact for context.'}
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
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
