import React from 'react';

export const hidden = new Set(['schema_version', 'evidence', 'normalized_name', 'extraction_warnings']);
const defaultLabel = value => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
export const present = value => value !== null && value !== undefined && value !== '' &&
  (Array.isArray(value) ? value.some(present) : typeof value === 'object'
    ? Object.entries(value).some(([key, item]) => !hidden.has(key) && present(item))
    : value !== false);

export function Fields({ value, fieldKey, label = defaultLabel }) {
  if (Array.isArray(value)) {
    if (!value.length) return <p className="missing">Not provided</p>;
    if (fieldKey === 'description') return <p className="profile-description">{value.join(' ')}</p>;
    if (value.every(item => typeof item !== 'object' || item?.raw_name)) {
      return <div className="profile-values">{value.map((item, index) =>
        <div key={index}>{item?.raw_name ?? String(item)}</div>)}</div>;
    }
    return <div className="records">{value.map((item, index) => <div className="record" key={index}><Fields value={item} label={label} /></div>)}</div>;
  }
  if (value && typeof value === 'object') return <dl>{Object.entries(value).filter(([key, item]) => !hidden.has(key) && present(item)).map(([key, item]) => <div className="field" key={key}><dt>{label(key)}</dt><dd><Fields value={item} fieldKey={key} label={label} /></dd></div>)}</dl>;
  return <span>{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value ?? 'Not provided')}</span>;
}
