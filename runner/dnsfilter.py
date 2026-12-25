"""Local name server while the app runs: it answers only for the hosts the runner itself needs.

dnsfilter.py UPSTREAM  (listens on 127.0.0.1:53 and ::1:53, UDP). Every other name is refused.
"""
import selectors
import socket
import sys

ALLOWED = ("github.com", "githubusercontent.com", "blob.core.windows.net", "githubapp.com")


def name_of(packet):
    parts, i = [], 12
    while i < len(packet) and packet[i]:
        parts.append(packet[i + 1:i + 1 + packet[i]].decode("ascii", "replace"))
        i += 1 + packet[i]
    return ".".join(parts).lower()


def allowed(name):
    return any(name == a or name.endswith("." + a) for a in ALLOWED)


def main(upstream):
    watch = selectors.DefaultSelector()
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        server = socket.socket(family, socket.SOCK_DGRAM)
        server.bind((address, 53))
        watch.register(server, selectors.EVENT_READ, None)
    print("ready", flush=True)
    while True:
        for key, _ in watch.select(1):
            sock = key.fileobj
            try:
                if key.data is None:  # a question from this computer
                    packet, client = sock.recvfrom(4096)
                    if len(packet) < 17:
                        continue
                    if allowed(name_of(packet)):
                        forward = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        forward.sendto(packet, (upstream, 53))
                        watch.register(forward, selectors.EVENT_READ, (sock, client))
                    else:
                        sock.sendto(packet[:2] + b"\x81\x85" + packet[4:6] + b"\0" * 6 + packet[12:], client)
                else:  # the answer of the real name server
                    server, client = key.data
                    watch.unregister(sock)
                    server.sendto(sock.recvfrom(4096)[0], client)
                    sock.close()
            except OSError:
                pass


if __name__ == "__main__":
    main(sys.argv[1])
