import React, { useEffect, useState } from 'react';
import { requestApi, responseJson } from '../../../shared/api/api';

export default function TextCvPreview({ source }) {
  const [result, setResult] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    const read = typeof source === 'string'
      ? requestApi(source, { signal: controller.signal }).then(response =>
        response.ok ? response.text() : responseJson(response))
      : source.text();
    read.then(text => {
      if (!controller.signal.aborted) setResult({ source, text });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ source, error: error.message });
    });
    return () => controller.abort();
  }, [source]);

  if (result?.source !== source) return <p className="preview-loading" role="status">Loading document…</p>;
  if (result.error) return <p className="error" role="alert">{result.error}</p>;
  return <pre>{result.text}</pre>;
}
