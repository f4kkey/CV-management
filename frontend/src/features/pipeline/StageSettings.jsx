import React, { useState } from 'react';
import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors } from '@dnd-kit/core';
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { api, jsonOptions } from '../../shared/api/api';
import Icon from '../../shared/ui/Icon';

const pinned = stage => stage.is_initial || stage.kind === 'offer';

function SortableStage({ stage, disabled, children }) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: stage.id, disabled });
  const style = { transform: transform ? 'translate3d(' + transform.x + 'px,' + transform.y + 'px,0)' : undefined, transition };
  return <div ref={setNodeRef} style={style} className={isDragging ? 'stage-sorting' : ''}>
    <button type="button" ref={setActivatorNodeRef} className="drag-handle" disabled={disabled}
      {...attributes} {...listeners} aria-label={'Drag stage ' + stage.name}><Icon name="grip" /></button>
    {children}
  </div>;
}

export default function StageSettings({ job, stages, busy, onChanged, onError }) {
  const [newStage, setNewStage] = useState('');
  const [editing, setEditing] = useState(null);
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);
  const disabled = busy || saving;
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  async function mutate(path, options) {
    if (disabled) return false;
    setSaving(true);
    try { await api(path, options); await onChanged(); return true; }
    catch (problem) { onError(problem.message); return false; }
    finally { setSaving(false); }
  }
  async function addStage(event) {
    event.preventDefault();
    if (!newStage.trim()) return;
    if (await mutate('/jobs/' + job.id + '/stages', jsonOptions('POST', { name: newStage.trim(), kind: 'active' }))) setNewStage('');
  }
  async function saveName(stage) {
    if (!name.trim()) return;
    if (await mutate('/jobs/' + job.id + '/stages/' + stage.id, jsonOptions('PATCH', { name: name.trim() }))) setEditing(null);
  }
  async function move(index, offset) {
    const target = index + offset;
    if (target < 0 || target >= stages.length || pinned(stages[index]) || pinned(stages[target])) return;
    await mutate('/jobs/' + job.id + '/stages/order', jsonOptions('PUT', { stage_ids: arrayMove(stages, index, target).map(stage => stage.id) }));
  }
  function finishDrag({ active, over }) {
    if (!over || active.id === over.id) return;
    const from = stages.findIndex(stage => stage.id === active.id);
    const to = stages.findIndex(stage => stage.id === over.id);
    move(from, to - from);
  }
  return <div className="stage-settings">
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={finishDrag}>
      <SortableContext items={stages.map(stage => stage.id)} strategy={verticalListSortingStrategy}>
        <div className="stage-settings-list">
          {stages.map((stage, index) => <SortableStage key={stage.id} stage={stage} disabled={disabled || !!editing || pinned(stage)}>
            {editing === stage.id
              ? <input aria-label={'Rename ' + stage.name} value={name} onChange={event => setName(event.target.value)} />
              : <span><strong>{stage.name}</strong><small>{stage.is_initial ? 'Initial' : stage.kind === 'offer' ? 'Offer' : stage.application_count + ' active'}</small></span>}
            <span className="stage-settings-actions">
              {editing === stage.id ? <>
                <button className="text-button" type="button" disabled={disabled} onClick={() => saveName(stage)}>Save</button>
                <button className="text-button" type="button" disabled={disabled} onClick={() => setEditing(null)}>Cancel</button>
              </> : <button className="text-button" type="button" disabled={disabled} onClick={() => { setEditing(stage.id); setName(stage.name); }}>Rename</button>}
              <button className="text-button" type="button" aria-label={'Move ' + stage.name + ' up'} disabled={disabled || pinned(stage) || index === 0 || pinned(stages[index - 1])} onClick={() => move(index, -1)}>Up</button>
              <button className="text-button" type="button" aria-label={'Move ' + stage.name + ' down'} disabled={disabled || pinned(stage) || index === stages.length - 1 || pinned(stages[index + 1])} onClick={() => move(index, 1)}>Down</button>
              <button className="danger-text" type="button" disabled={disabled || stage.is_initial || stage.kind === 'offer'}
                onClick={() => mutate('/jobs/' + job.id + '/stages/' + stage.id, { method: 'DELETE' })}>Deactivate</button>
            </span>
          </SortableStage>)}
        </div>
      </SortableContext>
    </DndContext>
    <form className="stage-add" onSubmit={addStage}>
      <label>New stage<input value={newStage} disabled={disabled} onChange={event => setNewStage(event.target.value)} placeholder="e.g. Technical interview" /></label>
      <button disabled={disabled || !newStage.trim()}>Add stage</button>
    </form>
  </div>;
}
