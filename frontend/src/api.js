export async function responseJson(response) {
  const data = response.status === 204 ? null : await response.json();
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === 'string' ? detail : detail?.message || 'The request could not be completed.');
  }
  return data;
}

export function api(path, options) {
  return fetch(`/api${path}`, options).then(responseJson);
}

export function jsonOptions(method, body) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}
