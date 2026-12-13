"""Control OBS recording over obs-websocket v5 (localhost:4455, no auth), for recording runs on the rig itself.

obs_rec.py start | stop | status | call REQUEST [JSON]
    stop prints the path of the finished recording; call sends any obs-websocket request. Needs the `websockets` package.
    Tip: record a window capture of aquamark.exe (Windows Graphics Capture) rather than the whole display, so the desktop
    and the taskbar stay out of the recording."""
import json
import sys

from websockets.sync.client import connect


def request(kind, data=None):
    with connect("ws://127.0.0.1:4455", open_timeout=5) as ws:
        json.loads(ws.recv())                                        # Hello
        ws.send(json.dumps({"op": 1, "d": {"rpcVersion": 1}}))
        json.loads(ws.recv())                                        # Identified
        ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": "1", "requestData": data or {}}}))
        while True:
            m = json.loads(ws.recv())
            if m["op"] == 7:
                return m["d"]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "call":                                                # obs_rec.py call RequestType '{"json": "data"}'
        d = request(sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else None)
    else:
        d = request({"start": "StartRecord", "stop": "StopRecord", "status": "GetRecordStatus"}[cmd])
    st = d["requestStatus"]
    if not st["result"]:
        print("error:", st.get("code"), st.get("comment", ""))
        sys.exit(1)
    print(json.dumps(d.get("responseData", {})))


if __name__ == "__main__":
    main()
