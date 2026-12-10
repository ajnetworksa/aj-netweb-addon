"""
go2rtc exec child for smart-station door stations (see sip_station.py).

  sip_relay.py video <station_id> <rtsp output>   - asks the Intercom add-on to start the call and publish it
  sip_relay.py talk  <station_id>                 - forwards go2rtc's back-channel audio (A-law, stdin)

It only talks to the add-on over a local Unix socket; it holds no passwords.
"""
import json
import socket
import sys

RELAY_SOCKET = "/tmp/ajn-sip-relay.sock"


def main(argv):
    if len(argv) < 3 or argv[1] not in ("video", "talk"):
        sys.stderr.write("usage: sip_relay.py video|talk <station_id> [output]\n")
        return 2
    mode, station = argv[1], argv[2]
    req = {"mode": mode, "station": station}
    if mode == "video":
        if len(argv) < 4:
            return 2
        req["output"] = argv[3]
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(RELAY_SOCKET)
    s.sendall((json.dumps(req) + "\n").encode())
    reply = s.makefile("rb").readline().decode(errors="replace").strip()
    if reply != "ok":
        sys.stderr.write(f"door station: {reply}\n")
        return 1
    if mode == "video":
        s.recv(1)            # blocks until the call ends; go2rtc kills us when nobody watches
        return 0
    stdin = sys.stdin.buffer
    while True:
        data = stdin.read1(1600) if hasattr(stdin, "read1") else stdin.read(160)
        if not data:
            return 0
        s.sendall(data)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
