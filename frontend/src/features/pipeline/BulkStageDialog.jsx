import React, { useEffect, useRef, useState } from 'react';

export default function BulkStageDialog({ count, job, stages, initialStage, busy, error, onSubmit, onClose, onReload }) {
  const dialog = useRef(null);
  const [stageId, setStageId] = useState(initialStage || '');
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog ref={dialog} className="confirm-dialog" aria-labelledby="bulk-stage-title"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <form onSubmit={event => { event.preventDefault(); if (stageId && !busy && !error) onSubmit(stageId); }}>
      <div className="confirm-dialog-content">
        <h2 id="bulk-stage-title">Move {count} {count === 1 ? 'application' : 'applications'}</h2>
        <p>{job.title}</p>
        <label>Move to stage<select value={stageId} disabled={busy} required onChange={event => setStageId(event.target.value)}>
          <option value="">Choose a stage</option>
          {stages.map(stage => <option key={stage.id} value={stage.id}>{stage.name}</option>)}
        </select></label>
        {error && <div className="error" role="alert"><p>{error}</p>
          <button type="button" className="text-button" disabled={busy} onClick={onReload}>Reload list</button></div>}
      </div>
      <div className="confirm-dialog-actions">
        <button type="button" className="secondary" disabled={busy} onClick={onClose}>Cancel</button>
        <button disabled={busy || !stageId || !!error}>{busy ? 'Moving…' : 'Move applications'}</button>
      </div>
    </form>
  </dialog>;
}
