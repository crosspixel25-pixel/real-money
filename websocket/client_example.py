"""Minimal WebSocket consumer for the BOMEKI dashboard feed."""
import asyncio, json, sys
import websockets


async def main(token: str, url: str = "ws://127.0.0.1:8000/ws/dashboard"):
    async with websockets.connect(f"{url}?token={token}") as ws:
        while True:
            msg = json.loads(await ws.recv())
            payload = msg.get("payload", {})
            if msg["type"] == "snapshot":
                acct = payload.get("account", {})
                print(f"[snapshot] equity={acct.get('equity')} positions={len(payload.get('positions', []))}")
            elif msg["type"] == "signal":
                print(f"[signal] {payload.get('symbol')} {payload.get('side')} {payload.get('strategy')} "
                      f"q={payload.get('quality')} status={payload.get('status')}")
            elif msg["type"] == "order":
                print(f"[order] {payload.get('symbol')} ok={payload.get('ok')} retcode={payload.get('retcode')} "
                      f"msg={payload.get('message')}")
            elif msg["type"] == "trade_closed":
                print(f"[closed] {payload.get('symbol')} pnl={payload.get('profit')}")
            elif msg["type"] == "heartbeat":
                print(f"[heartbeat] healthy={payload.get('healthy')} connected={payload.get('connected')}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python websocket/client_example.py <JWT>")
    asyncio.run(main(sys.argv[1]))
