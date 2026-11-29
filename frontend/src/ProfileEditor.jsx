import React from 'react';
import Icon from './Icon';

const fields = {
  work_experience: ['job_title', 'company', 'location', 'start_date', 'end_date'],
  education: ['institution', 'degree', 'field_of_study', 'start_date', 'end_date', 'grade'],
  projects: ['name', 'description', 'url'],
  certifications: ['name', 'issuer', 'issue_date', 'expiration_date', 'credential_id'],
};

const title = value => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
const splitLines = value => value.split('\n').map(item => item.trim()).filter(Boolean);

function TextField({ name, value, onChange, multiline = false }) {
  const control = multiline
    ? <textarea value={value || ''} onChange={event => onChange(event.target.value)} />
    : <input value={value || ''} onChange={event => onChange(event.target.value)} />;
  return <label><span>{title(name)}</span>{control}</label>;
}

function RecordList({ name, value, onChange }) {
  const records = value || [];
  const update = (index, field, next) => onChange(records.map((item, position) => position === index ? { ...item, [field]: next } : item));
  return <section className="editor-group">
    <div className="editor-heading"><h3>{title(name)}</h3><button type="button" className="secondary" onClick={() => onChange([...records, {}])}><Icon name="plus" size={14} /> Add</button></div>
    {records.map((record, index) => <div className="editor-record" key={index}>
      <div className="form-grid">
        {fields[name].map(field => <TextField key={field} name={field} value={record[field]} onChange={next => update(index, field, next || null)} multiline={field === 'description'} />)}
        {name === 'work_experience' && <label className="check-field"><input type="checkbox" checked={!!record.is_current} onChange={event => update(index, 'is_current', event.target.checked)} /> Current position</label>}
        {name === 'work_experience' && <TextField name="description" multiline value={(record.description || []).join('\n')} onChange={next => update(index, 'description', splitLines(next))} />}
        {name === 'projects' && <TextField name="technologies" value={(record.technologies || []).join(', ')} onChange={next => update(index, 'technologies', next.split(',').map(item => item.trim()).filter(Boolean))} />}
      </div>
      <button type="button" className="danger-text" onClick={() => onChange(records.filter((_, position) => position !== index))}>Remove</button>
    </div>)}
    {!records.length && <p className="missing">No records.</p>}
  </section>;
}

export default function ProfileEditor({ profile, onChange, onSave, onCancel, saving }) {
  const personal = profile.personal_information || {};
  const setProfile = (key, value) => onChange({ ...profile, [key]: value });
  const setPersonal = (key, value) => setProfile('personal_information', { ...personal, [key]: value });
  return <form className="profile-editor" onSubmit={event => { event.preventDefault(); onSave(); }}>
    <section className="editor-group">
      <h3>Personal information</h3>
      <div className="form-grid">
        <TextField name="full_name" value={personal.full_name} onChange={value => setPersonal('full_name', value || null)} />
        <TextField name="location" value={personal.location} onChange={value => setPersonal('location', value || null)} />
        <TextField name="emails" value={(personal.emails || []).join(', ')} onChange={value => setPersonal('emails', value.split(',').map(item => item.trim()).filter(Boolean))} />
        <TextField name="phones" value={(personal.phones || []).join(', ')} onChange={value => setPersonal('phones', value.split(',').map(item => item.trim()).filter(Boolean))} />
        <TextField name="linkedin_url" value={personal.linkedin_url} onChange={value => setPersonal('linkedin_url', value || null)} />
        <TextField name="portfolio_url" value={personal.portfolio_url} onChange={value => setPersonal('portfolio_url', value || null)} />
      </div>
    </section>
    <section className="editor-group">
      <TextField name="summary" multiline value={profile.summary} onChange={value => setProfile('summary', value || null)} />
      <TextField name="skills" value={(profile.skills || []).map(item => item.raw_name).join(', ')} onChange={value => setProfile('skills', value.split(',').map(raw_name => raw_name.trim()).filter(Boolean).map(raw_name => ({ raw_name, normalized_name: null })))} />
      <TextField name="languages" value={(profile.languages || []).map(item => `${item.name}${item.proficiency ? ` | ${item.proficiency}` : ''}`).join(', ')} onChange={value => setProfile('languages', value.split(',').map(item => item.trim()).filter(Boolean).map(item => { const [name, proficiency] = item.split('|').map(part => part.trim()); return { name, proficiency: proficiency || null }; }))} />
      <TextField name="awards" value={(profile.awards || []).join(', ')} onChange={value => setProfile('awards', value.split(',').map(item => item.trim()).filter(Boolean))} />
    </section>
    {Object.keys(fields).map(name => <RecordList key={name} name={name} value={profile[name]} onChange={value => setProfile(name, value)} />)}
    <div className="editor-actions"><button type="button" className="secondary" onClick={onCancel}>Cancel</button><button disabled={saving}>{saving ? 'Saving...' : 'Save profile'}</button></div>
  </form>;
}
