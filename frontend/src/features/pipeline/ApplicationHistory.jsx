import React from 'react';

export default function ApplicationHistory({ items }) {
  return <div className="pipeline-history" aria-label="Application history">
    {items.map(item => <div key={item.id}>
      <i aria-hidden="true" />
      <span>
        <strong>{item.event_type === 'moved'
          ? `${item.from_stage_name || 'Created'} to ${item.to_stage_name}`
          : item.event_type === 'cv_changed' ? 'CV changed'
            : item.event_type.replace(/^./, value => value.toUpperCase())}</strong>
        {item.event_type === 'cv_changed' && <small className="cv-choice-filename">{item.from_cv_filename || 'No previous CV'} → {item.to_cv_filename}</small>}
        {item.disposition_reason_name && <small>{item.disposition_reason_name}</small>}
        <small>{item.actor?.username || (item.actor_kind === 'system' ? 'System' : 'Unknown author')}</small>
        {item.note && <small>{item.note}</small>}
      </span>
      <time>{new Date(item.changed_at).toLocaleString()}</time>
    </div>)}
    {!items.length && <p>No history recorded.</p>}
  </div>;
}
