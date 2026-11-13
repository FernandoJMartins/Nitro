#!/usr/bin/env python3
"""Ponte local HTTP CONNECT -> SOCKS5 com auth (para Chromium/Playwright).

O Chromium não autentica SOCKS5; este mini-proxy escuta em 127.0.0.1:8888,
aceita CONNECT e tunela os bytes pelo SOCKS5 de config.json. O instagrapi
também pode usar a ponte como proxy HTTP normal.
"""
import json
import socket
import socketserver
import sys
import threading
import urllib.parse

import socks  # PySocks

CFG = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "config.json"))
UPSTREAM = CFG.get("upstream_proxy") or CFG["proxy"]
LISTEN = ("127.0.0.1", int(CFG.get("bridge_port", 8888)))

p = urllib.parse.urlsplit(UPSTREAM)
SOCKS_HOST, SOCKS_PORT = p.hostname, p.port or 1080
SOCKS_USER = urllib.parse.unquote(p.username or "")
SOCKS_PASS = urllib.parse.unquote(p.password or "")


def socks_connect(host, port):
    s = socks.socksocket()
    # rdns=True -> o DNS resolve no servidor SOCKS (IP de saída resolve do lado residencial)
    s.set_proxy(socks.SOCKS5, SOCKS_HOST, SOCKS_PORT, True, SOCKS_USER, SOCKS_PASS)
    s.settimeout(30)
    s.connect((host, port))
    return s


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            data = self.request.recv(65536)
            if not data:
                return
            first = data.decode("latin1", "replace")
            line = first.split("\r\n")[0]
            if not line.startswith("CONNECT"):
                self.request.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                return
            host, port = line.split(" ")[1].rsplit(":", 1)
            try:
                upstream = socks_connect(host, int(port))
            except Exception:  # noqa: BLE001
                self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                return
            self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            rest = data.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in data else b""
            self._tunnel(self.request, upstream, rest)
        except Exception:  # noqa: BLE001
            pass

    def _tunnel(self, a, b, leftover):
        if leftover:
            try:
                b.sendall(leftover)
            except Exception:  # noqa: BLE001
                return

        def pump(src, dst):
            try:
                while True:
                    d = src.recv(65536)
                    if not d:
                        break
                    dst.sendall(d)
            except Exception:  # noqa: BLE001
                pass
            try:
                dst.shutdown(socket.SHUT_WR)
            except Exception:  # noqa: BLE001
                pass

        t1 = threading.Thread(target=pump, args=(a, b), daemon=True)
        t2 = threading.Thread(target=pump, args=(b, a), daemon=True)
        t1.start()
        t2.start()
        t1.join(90)
        t2.join(90)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    print(f"ponte ouvindo em {LISTEN[0]}:{LISTEN[1]} -> {SOCKS_HOST}:{SOCKS_PORT}", flush=True)
    with Server(LISTEN, Handler) as srv:
        srv.serve_forever()
