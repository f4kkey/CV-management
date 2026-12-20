import React from 'react';
import PdfPreview from './PdfPreview';
import TextCvPreview from './TextCvPreview';

export default function OriginalCv({ filename, source }) {
  const extension = filename?.split('.').at(-1).toLowerCase();
  return <section className="original-cv" aria-label="Selected CV">
    <div className="original-cv-file">
      <strong>{filename}</strong>
      <a href={source} target="_blank" rel="noreferrer" aria-label={'Open ' + filename}>Open original</a>
    </div>
    <div className="original-cv-preview" key={source}>
      {extension === 'pdf' ? <PdfPreview source={source} />
        : ['txt', 'md'].includes(extension) ? <TextCvPreview source={source} />
          : <p>Open the original file to view this document.</p>}
    </div>
  </section>;
}
