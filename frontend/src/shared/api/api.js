const safeMethods = new Set(['GET', 'HEAD', 'OPTIONS']);
export const sessionExpiredEvent = 'cv-session-expired';
let csrfToken = '';

export function setSessionToken(token) {
  csrfToken = token || '';
}

export async function responseJson(response) {
  if (response.ok) return response.status === 204 ? null : response.json();
  const data = await response.json().catch(() => null);
  const detail = data?.detail;
  const error = new Error(typeof detail === 'string' ? detail : detail?.message || 'The request could not be completed.');
  error.detail = detail;
  error.status = response.status;
  throw error;
}

export async function requestApi(path, options = {}) {
  if (!path.startsWith('/api/')) throw new Error('Invalid application API path.');
  const providedToken = csrfToken;
  const headers = new Headers(options.headers);
  if (providedToken && !safeMethods.has((options.method || 'GET').toUpperCase())) {
    headers.set('X-CSRF-Token', providedToken);
  }
  const response = await fetch(path, { ...options, headers, credentials: 'same-origin' });
  if (response.status === 401 && providedToken && providedToken === csrfToken && !path.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event(sessionExpiredEvent));
  }
  return response;
}

export function api(path, options) {
  return requestApi(`/api${path}`, options).then(responseJson);
}

export function jsonOptions(method, body) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}
