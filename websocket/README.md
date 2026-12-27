# WebSocket feed

Endpoint: `ws://<host>:8000/ws/dashboard?token=<jwt>`

The dashboard currently uses HTTP polling (`/api/dashboard`, 4s) because it works through
every proxy; the WebSocket feed is available for lower-latency clients.

## Message envelope

```json
{ "type": "signal" | "signal_update" | "order" | "trade_closed" | "cycle"
          | "emergency_stop" | "suspension" | "resumed" | "snapshot" | "heartbeat",
  "payload": { ... },
  "ts": "2026-01-01T12:00:00+00:00" }
```

The first message after connecting is always a full `snapshot` (same shape as `/api/dashboard`).
`heartbeat` is emitted every 5s of silence and carries engine health.

## Example client

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@bomeki.ai","password":"demo-password-123"}' | jq -r .access_token)
python websocket/client_example.py "$TOKEN"
```
