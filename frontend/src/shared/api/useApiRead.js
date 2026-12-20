import { useEffect, useState } from 'react';
import { api } from './api';

export function useApiRead(path, revision = 0) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ path, revision, data }); })
      .catch(error => { if (!controller.signal.aborted) setResult({ path, revision, error }); });
    return () => controller.abort();
  }, [path, revision]);
  return path && result?.path === path ? result : null;
}
