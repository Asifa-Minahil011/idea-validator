# Use Server-Sent Events for live agent progress

**Status:** Accepted

**Context:** The UI must show the running agent, its tool calls and spend as they happen (U3). Traffic is one-way: server to browser. The user's only inputs during a run (approve, answer) are separate, rare requests.

**Options:** (1) WebSocket, (2) Server-Sent Events, (3) polling `/runs/{id}` every second.

**Decision:** SSE on `GET /runs/{id}/events`.

**Why:**
- One-way streaming is exactly what SSE does; `EventSource` reconnects by itself.
- Works through the nginx Ingress with two annotations (`proxy-buffering: off`, long `proxy-read-timeout`); no upgrade handshake.
- The server replays all past events when a client connects, so a page refresh or reconnect loses nothing (tested in the end-to-end script).
- Approve/decline and answers use ordinary POSTs, which also keep rate limiting and auth in one place.

**Cost:** `EventSource` cannot send an `Authorization` header, so the token is accepted as a `?token=` query parameter on this one route (visible in access logs; tokens expire after 12 h). Not suitable for binary or high-frequency two-way traffic.

**AI use:** Options drafted by AI; the reasoning and the token trade-off were checked and accepted by us.
