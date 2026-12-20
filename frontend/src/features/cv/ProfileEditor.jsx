import React, { useState } from 'react';
import Icon from '../../shared/ui/Icon';

const fields = {
  work_experience: ['job_title', 'company', 'location', 'start_date', 'end_date'],
  education: ['institution', 'degree', 'field_of_study', 'start_date', 'end_date', 'grade'],
  projects: ['name', 'description', 'url'],
  certifications: ['name', 'issuer', 'issue_date', 'expiration_date', 'credential_id'],
};

const fieldTitles = { linkedin_url: 'LinkedIn URL', portfolio_url: 'Portfolio URL', url: 'URL' };
const title = value => fieldTitles[value] || value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
const splitList = (value, separator = ',') => value.split(separator).map(item => item.trim()).filter(Boolean);

function ListField({ name, value, onChange, multiline }) {
  const [typing, setTyping] = useState(null);
  const Control = multiline ? 'textarea' : 'input';
  return <label>
    <span>{title(name)}</span>
    <Control value={typing ?? value}
      onChange={event => {
        setTyping(event.target.value);
        onChange(splitList(event.target.value, multiline ? '\n' : ','));
      }}
      onBlur={() => setTyping(null)}
    />
  </label>;
}

function TextField({ name, value, onChange, multiline = false }) {
  const control = multiline
    ? <textarea value={value || ''} onChange={event => onChange(event.target.value)} />
    : <input value={value || ''} onChange={event => onChange(event.target.value)} />;
  return <label><span>{title(name)}</span>{control}</label>;
}

function RecordList({ name, value, onChange, compact }) {
  const records = value || [];
  const update = (index, field, next) => onChange(records.map((item, position) => position === index ? { ...item, [field]: next } : item));
  const add = <button type="button" className="secondary" onClick={() => onChange([...records, {}])}><Icon name="plus" size={14} /> Add record</button>;
  const content = <>
    {records.map((record, index) => <div className="editor-record" key={index}>
      <div className="form-grid">
        {fields[name].map(field => <TextField key={field} name={field} value={record[field]} onChange={next => update(index, field, next || null)} multiline={field === 'description'} />)}
        {name === 'work_experience' && <label className="check-field"><input type="checkbox" checked={!!record.is_current} onChange={event => update(index, 'is_current', event.target.checked)} /> Current position</label>}
        {name === 'work_experience' && <ListField name="description" multiline value={(record.description || []).join(' ')} onChange={next => update(index, 'description', next)} />}
        {name === 'projects' && <ListField name="technologies" value={(record.technologies || []).join(', ')} onChange={next => update(index, 'technologies', next)} />}
      </div>
      <button type="button" className="danger-text" onClick={() => onChange(records.filter((_, position) => position !== index))}>Remove</button>
    </div>)}
  </>;
  if (compact) return <details className="import-editor-section">
    <summary>{title(name)}{records.length > 0 && <span>{records.length}</span>}<Icon name="chevronDown" size={16} /></summary>
    <div className="editor-group">{content}{add}</div>
  </details>;
  return <section className="editor-group">
    <div className="editor-heading"><h3>{title(name)}</h3>{add}</div>
    {content}
    {!records.length && <p className="missing">No records.</p>}
  </section>;
}

export default function ProfileEditor({ profile, onChange, onSave, onCancel, saving, formId, compact = false }) {
  const personal = profile.personal_information || {};
  const setProfile = (key, value) => onChange({ ...profile, [key]: value });
  const setPersonal = (key, value) => setProfile('personal_information', { ...personal, [key]: value });
  const contact = <>
    <ListField name="phones" value={(personal.phones || []).join(', ')} onChange={value => setPersonal('phones', value)} />
    <TextField name="linkedin_url" value={personal.linkedin_url} onChange={value => setPersonal('linkedin_url', value || null)} />
    <TextField name="portfolio_url" value={personal.portfolio_url} onChange={value => setPersonal('portfolio_url', value || null)} />
  </>;
  const additional = <>
    <TextField name="summary" multiline value={profile.summary} onChange={value => setProfile('summary', value || null)} />
    <ListField name="languages" value={(profile.languages || []).map(item => `${item.name}${item.proficiency ? ` | ${item.proficiency}` : ''}`).join(', ')} onChange={value => setProfile('languages', value.map(item => {
      const [name, proficiency] = item.split('|').map(part => part.trim());
      return { name, proficiency: proficiency || null };
    }).filter(item => item.name))} />
    <ListField name="awards" value={(profile.awards || []).join(', ')} onChange={value => setProfile('awards', value)} />
  </>;
  const skills = <ListField name="skills" value={(profile.skills || []).map(item => item.raw_name).join(', ')}
    onChange={value => setProfile('skills', value.map(raw_name => ({ raw_name, normalized_name: null })))} />;
  return <form id={formId} className="profile-editor" onSubmit={event => { event.preventDefault(); onSave(); }}>
    <fieldset className="profile-editor-fields" disabled={saving}>
      <section className="editor-group">
        {!compact && <h3>Personal information</h3>}
        <div className="form-grid">
          <TextField name="full_name" value={personal.full_name} onChange={value => setPersonal('full_name', value || null)} />
          <ListField name="emails" value={(personal.emails || []).join(', ')} onChange={value => setPersonal('emails', value)} />
          <TextField name="location" value={personal.location} onChange={value => setPersonal('location', value || null)} />
          {!compact && contact}
        </div>
      </section>
      {compact ? <>
        <details className="import-editor-section"><summary>Contact and links<Icon name="chevronDown" size={16} /></summary>
          <div className="editor-group"><div className="form-grid">{contact}</div></div>
        </details>
        <details className="import-editor-section"><summary>Skills<Icon name="chevronDown" size={16} /></summary>
          <div className="editor-group">{skills}</div>
        </details>
        <details className="import-editor-section"><summary>Additional details<Icon name="chevronDown" size={16} /></summary>
          <div className="editor-group">{additional}</div>
        </details>
      </> : <section className="editor-group">{skills}{additional}</section>}
      {Object.keys(fields).map(name => <RecordList key={name} name={name} compact={compact} value={profile[name]} onChange={value => setProfile(name, value)} />)}
    </fieldset>
    {!compact && <div className="editor-actions"><button type="button" className="secondary" onClick={onCancel}>Cancel</button><button disabled={saving}>{saving ? 'Saving...' : 'Save profile'}</button></div>}
  </form>;
}
