const pendingTokenRequests = new Map();
const accessTokensByClient = new Map();

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('message', (event) => {
  const data = event.data;
  if (data?.type === 'NIGHTFLEX_STREAM_TOKEN_UPDATE') {
    const clientId = event.source?.id;
    if (clientId && typeof data.accessToken === 'string') {
      accessTokensByClient.set(clientId, data.accessToken);
    } else if (clientId) {
      accessTokensByClient.delete(clientId);
    }
    event.ports[0]?.postMessage({ type: 'NIGHTFLEX_STREAM_TOKEN_ACK' });
    return;
  }
  if (data?.type !== 'NIGHTFLEX_STREAM_TOKEN_RESPONSE' || !data.requestId) return;
  const pending = pendingTokenRequests.get(data.requestId);
  if (pending && pending.clientId === event.source?.id) {
    pendingTokenRequests.delete(data.requestId);
    pending.resolve(typeof data.accessToken === 'string' ? data.accessToken : null);
  }
});

async function requestToken(clientId) {
  const client = clientId ? await self.clients.get(clientId) : null;
  if (!client) return null;
  const requestId = crypto.randomUUID();
  return new Promise((resolve) => {
    const timeout = setTimeout(() => {
      pendingTokenRequests.delete(requestId);
      resolve(null);
    }, 1000);
    pendingTokenRequests.set(requestId, { clientId, resolve: (token) => {
      clearTimeout(timeout);
      resolve(token);
    }});
    client.postMessage({ type: 'NIGHTFLEX_STREAM_TOKEN_REQUEST', requestId });
  });
}

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (!url.pathname.startsWith('/api/v1/stream/watch/') && !url.pathname.startsWith('/api/v1/stream/subtitles/')) return;
  event.respondWith((async () => {
    const clientId = event.clientId || event.resultingClientId;
    // Worker globals disappear whenever the browser stops the worker. Request
    // the in-memory token from the owning page in that case; keeping tokens per
    // client also prevents one signed-in tab from authorizing another tab.
    const accessToken = accessTokensByClient.get(clientId) ?? await requestToken(clientId);
    if (!accessToken) return fetch(event.request);
    const headers = new Headers(event.request.headers);
    headers.set('Authorization', `Bearer ${accessToken}`);
    // Native media requests use `no-cors`; cloning that request preserves its
    // restricted header guard and silently drops Authorization. This route is
    // same-origin by design, so recreate it with a same-origin request guard.
    return fetch(new Request(event.request.url, {
      method: event.request.method,
      headers,
      mode: 'same-origin',
      credentials: 'same-origin',
      cache: event.request.cache,
      redirect: event.request.redirect,
      referrer: event.request.referrer,
      referrerPolicy: event.request.referrerPolicy,
      integrity: event.request.integrity,
    }));
  })());
});
