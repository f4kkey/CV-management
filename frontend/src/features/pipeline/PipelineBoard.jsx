import React, { useState } from 'react';
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor,
  closestCenter, useDroppable, useSensor, useSensors,
} from '@dnd-kit/core';
import { ApplicationCard } from './ApplicationRows';

function StageColumn({ stage, children, count, disabled }) {
  const { setNodeRef, isOver } = useDroppable({ id: stage.id, disabled });
  return <section ref={setNodeRef} className={'pipeline-column' + (isOver ? ' pipeline-drop-target' : '')} aria-label={stage.name}>
    <header><span><strong>{stage.name}</strong><small>{stage.application_count} active in job</small></span>
      <b title="Applications on this page">{count}</b></header>
    <div>{children}</div>
  </section>;
}

export default function PipelineBoard({ stages, stageFilter, applications, busy, history, onMove, onAction, onHistory, onInspect }) {
  const [dragged, setDragged] = useState(null);
  const disabled = busy || !['open', 'paused'].includes(applications[0]?.job.status || 'open');
  function stageCoordinates(event, { currentCoordinates, context }) {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.code)) return undefined;
    event.preventDefault();
    const currentId = context.over?.id || context.active?.data.current?.application.current_stage.id;
    const index = stages.findIndex(stage => stage.id === currentId);
    const next = stages[index + (event.code === 'ArrowRight' ? 1 : -1)];
    const from = context.droppableRects.get(currentId);
    const to = next && context.droppableRects.get(next.id);
    if (!from || !to) return undefined;
    return { x: currentCoordinates.x + to.left - from.left, y: currentCoordinates.y + to.top - from.top };
  }
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: stageCoordinates }),
  );
  function finishDrag({ active, over }) {
    setDragged(null);
    const application = active.data.current?.application;
    if (application && over && application.current_stage.id !== over.id && !disabled) onMove(application, over.id);
  }
  return <DndContext sensors={sensors} collisionDetection={closestCenter}
    onDragStart={({ active }) => setDragged(active.data.current?.application)}
    onDragEnd={finishDrag} onDragCancel={() => setDragged(null)}>
    <div className="pipeline-board" aria-label="Active application pipeline">
      {stages.filter(stage => !stageFilter || stage.id === stageFilter).map(stage => {
        const items = applications.filter(item => item.current_stage.id === stage.id);
        return <StageColumn key={stage.id} stage={stage} count={items.length} disabled={disabled}>
          {items.map(application => <ApplicationCard key={application.id} application={application}
            stages={stages} busy={busy} history={history[application.id]}
            onMove={onMove} onAction={onAction} onInspect={onInspect} onHistory={onHistory} />)}
          {!items.length && <p className="pipeline-empty">No applications on this page.</p>}
        </StageColumn>;
      })}
    </div>
    <DragOverlay>{dragged && <article className="pipeline-drag-preview">
      <strong>{dragged.candidate.full_name || 'Unnamed candidate'}</strong>
      <small>{dragged.current_stage.name}</small>
    </article>}</DragOverlay>
  </DndContext>;
}
