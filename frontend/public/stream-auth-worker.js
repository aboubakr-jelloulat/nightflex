const pendingTokenRequests = new Map();
const pendingRefreshRequests = new Map();
const accessTokensByClient = new Map();
const refreshesByClient = new Map();
// This must cover the page's 15s session-lock wait, 30s refresh request, and
// scheduling overhead. Returning the original 401 sooner interrupts playback
// even when the page refresh will succeed.
const PAGE_REFRESH_TIMEOUT_MS = 50_000;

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
  if (data?.type === 'NIGHTFLEX_STREAM_TOKEN_REFRESH_RESPONSE' && data.requestId) {
    const pending = pendingRefreshRequests.get(data.requestId);
    if (pending && pending.clientId === event.source?.id) {
      pendingRefreshRequests.delete(data.requestId);
      pending.resolve(typeof data.accessToken === 'string' ? data.accessToken : null);
    }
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

async function requestRefreshFromPage(clientId) {
  const client = clientId ? await self.clients.get(clientId) : null;
  if (!client) return null;
  return new Promise((resolve) => {
    const requestId = crypto.randomUUID();
    const timeout = setTimeout(() => {
      pendingRefreshRequests.delete(requestId);
      resolve(null);
    }, PAGE_REFRESH_TIMEOUT_MS);
    pendingRefreshRequests.set(requestId, { clientId, resolve: (token) => {
      clearTimeout(timeout);
      resolve(token);
    }});
    client.postMessage({ type: 'NIGHTFLEX_STREAM_TOKEN_REFRESH_REQUEST', requestId });
  });
}

function authorizedStreamRequest(request, accessToken) {
  const headers = new Headers(request.headers);
  headers.set('Authorization', `Bearer ${accessToken}`);
  // Native media requests use `no-cors`; cloning that request preserves its
  // restricted header guard and silently drops Authorization. This route is
  // same-origin by design, so recreate it with a same-origin request guard.
  return new Request(request.url, {
    method: request.method,
    headers,
    mode: 'same-origin',
    credentials: 'same-origin',
    cache: request.cache,
    redirect: request.redirect,
    referrer: request.referrer,
    referrerPolicy: request.referrerPolicy,
    integrity: request.integrity,
    signal: request.signal,
  });
}

function tokenIdentity(accessToken) {
  try {
    const payload = accessToken.split('.')[1]?.replace(/-/g, '+').replace(/_/g, '/');
    const claims = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')));
    return typeof claims.sub === 'string' && claims.sub.length > 0 ? claims.sub : null;
  } catch {
    return null;
  }
}

function isSameAccountToken(candidate, original) {
  const originalIdentity = tokenIdentity(original);
  return originalIdentity !== null && tokenIdentity(candidate) === originalIdentity;
}

async function replacementTokenFromPage(clientId, rejectedToken) {
  const cached = accessTokensByClient.get(clientId);
  if (cached && cached !== rejectedToken) {
    return isSameAccountToken(cached, rejectedToken) ? cached : null;
  }
  const current = await requestToken(clientId);
  if (current && current !== rejectedToken) {
    if (!isSameAccountToken(current, rejectedToken)) return null;
    accessTokensByClient.set(clientId, current);
    return current;
  }
  return null;
}

async function refreshStreamToken(clientId, rejectedToken) {
  if (!clientId) return null;
  const activeRefresh = refreshesByClient.get(clientId);
  if (activeRefresh) return activeRefresh;

  const refresh = (async () => {
    // A normal apiFetch may have renewed the page while this 401 was in
    // flight. Reuse that token rather than rotating the refresh cookie again.
    const currentToken = await replacementTokenFromPage(clientId, rejectedToken);
    if (currentToken) return currentToken;

    // The page owns refresh-token rotation.  That keeps AuthContext, normal
    // API requests, and the media worker on one current access token.
    const accessToken = await requestRefreshFromPage(clientId);
    if (!accessToken || !isSameAccountToken(accessToken, rejectedToken)) return null;
    accessTokensByClient.set(clientId, accessToken);
    return accessToken;
  })().catch(() => null).finally(() => {
    refreshesByClient.delete(clientId);
  });
  refreshesByClient.set(clientId, refresh);
  return refresh;
}

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin
      || (!url.pathname.startsWith('/api/v1/stream/watch/') && !url.pathname.startsWith('/api/v1/stream/subtitles/'))) return;
  event.respondWith((async () => {
    const clientId = event.clientId || event.resultingClientId;
    // Worker globals disappear whenever the browser stops the worker. Request
    // the in-memory token from the owning page in that case; keeping tokens per
    // client also prevents one signed-in tab from authorizing another tab.
    const accessToken = accessTokensByClient.get(clientId) ?? await requestToken(clientId);
    if (!accessToken) return fetch(event.request);
    const response = await fetch(authorizedStreamRequest(event.request, accessToken));
    if (response.status !== 401) return response;

    // Video range requests bypass apiFetch. Refresh once per client (several
    // ranges can arrive at once), retain the replacement only in worker
    // memory, then replay the original request with the new bearer token.
    const refreshedToken = await refreshStreamToken(clientId, accessToken);
    return refreshedToken
      ? fetch(authorizedStreamRequest(event.request, refreshedToken))
      : response;
  })());
});
