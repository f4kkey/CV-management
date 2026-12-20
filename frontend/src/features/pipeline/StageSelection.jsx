import React from 'react';

export const candidateName = person => person.full_name || person.primary_email || 'Unnamed candidate';

export function PageCheckbox({ count, total, onChange, disabled }) {
  return <input type="checkbox" aria-label="Select all on this page" checked={total > 0 && count === total}
    disabled={disabled || total === 0} onChange={onChange}
    ref={input => { if (input) input.indeterminate = count > 0 && count < total; }} />;
}
