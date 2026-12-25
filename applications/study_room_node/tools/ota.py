#!/usr/bin/env python3
"""Update the study room node over MQTT (see OTA.md). Standard library only.

  tools/ota.py                 send build/study_room_node/study_room.signed.bin
  tools/ota.py --bootloader    send build/study_room_mcuboot/mcuboot.bin
"""
import argparse, hashlib, hmac, json, os, re, socket, ssl, struct, sys, time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(APP))
CHUNK = 512
ERRORS = {"z": "wrong size", "f": "flash error", "h": "wrong checksum", "i": "not a valid image",
          "b": "busy: the running firmware is still on trial, try again in a minute",
          "t": "the node does not know the time yet, try again", "g": "the node gave up waiting"}


def mac(key, *parts):
    return hmac.new(key, b"".join(parts), hashlib.sha256).digest()


class Sender:
    """PC side of ota_proto.c; feed() takes a message of the node and returns the answer or None."""

    def __init__(self, key, image, kind):
        self.key, self.image, self.kind = key, image, kind
        self.nonce = os.urandom(16)
        self.k_mac = self.k_enc = None
        self.off, self.fw, self.done, self.error = 0, None, False, None

    def hello(self):
        return b"H" + self.nonce

    def seal(self, body):
        return body + mac(self.k_mac, body)[:16]

    def feed(self, m):
        if m[:1] == b"N" and self.k_mac is None and len(m) >= 49 and m[1:17] == self.nonce:
            both = m[1:33]
            k_mac = mac(self.key, b"mac", both)
            if not hmac.compare_digest(mac(k_mac, m[:33])[:16], m[33:49]):
                return None  # not our node, or the wrong key
            self.k_mac, self.k_enc = k_mac, mac(self.key, b"enc", both)
            self.fw = m[49:].decode("ascii", "replace")
            return self.start()
        if self.k_mac is None:
            if m[:1] == b"E" and m[1:2] == b"t":
                self.error = "t"
            return None
        if m[:1] == b"R" and len(m) == 5:
            off = struct.unpack("<I", m[1:])[0]
            if off >= len(self.image) or off % CHUNK:
                return None
            self.off = off
            data = self.image[off:off + CHUNK]
            ks = b"".join(mac(self.k_enc, struct.pack("<I", off + i)) for i in range(0, len(data), 32))
            return self.seal(b"D" + m[1:] + bytes(a ^ b for a, b in zip(data, ks)))
        if m[:1] == b"F":
            self.done = True
        elif m[:1] == b"E":
            self.error = m[1:2].decode("ascii", "replace")
        return None

    def start(self):
        return self.seal(b"S" + self.kind + struct.pack("<I", len(self.image)) + hashlib.sha256(self.image).digest())


class Mqtt:
    """Just enough MQTT 3.1.1 (QoS 0) over TLS."""

    def __init__(self, host, port):
        raw = socket.create_connection((host, port), 10)
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        self.buf, self.last = b"", time.time()
        cid = b"ota-" + os.urandom(6).hex().encode()
        self.packet(0x10, b"\0\4MQTT\4\2\0\x3c" + struct.pack(">H", len(cid)) + cid)
        t, body = self.read(10)
        if t != 0x20 or body[1:] != b"\0":
            raise SystemExit("broker refused the connection")

    def packet(self, head, body):
        n, enc = len(body), b""
        while True:
            enc += bytes([n % 128 | (128 if n > 127 else 0)])
            n //= 128
            if not n:
                break
        self.s.sendall(bytes([head]) + enc + body)
        self.last = time.time()

    def publish(self, topic, payload):
        self.packet(0x30, struct.pack(">H", len(topic)) + topic.encode() + payload)

    def subscribe(self, *topics):
        self.packet(0x82, b"\0\1" + b"".join(struct.pack(">H", len(t)) + t.encode() + b"\0" for t in topics))

    def read(self, timeout):
        end = time.time() + timeout
        while True:
            n, shift = 0, 0
            for i in range(1, min(len(self.buf), 5)):
                n |= (self.buf[i] & 127) << shift
                shift += 7
                if not self.buf[i] & 128:
                    if len(self.buf) > i + n:
                        t, body = self.buf[0], self.buf[i + 1:i + 1 + n]
                        self.buf = self.buf[i + 1 + n:]
                        return t, body
                    break
            if time.time() - self.last > 25:
                self.packet(0xC0, b"")
            left = end - time.time()
            if left <= 0:
                return None, None
            self.s.settimeout(min(left, 5))
            try:
                d = self.s.recv(4096)
            except (socket.timeout, ssl.SSLWantReadError):
                continue
            if not d:
                raise ConnectionError("broker closed the connection")
            self.buf += d

    def message(self, timeout):
        """(topic, payload) or (None, None)"""
        end = time.time() + timeout
        while time.time() < end:
            t, body = self.read(end - time.time())
            if t is not None and t >> 4 == 3:
                n = struct.unpack(">H", body[:2])[0]
                return body[2:2 + n].decode(), body[2 + n:]
        return None, None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", nargs="?")
    p.add_argument("--bootloader", action="store_true")
    p.add_argument("--broker", default="broker.hivemq.com")
    p.add_argument("--prefix", default="bbzorba/home-hub/v1/study_room")
    p.add_argument("--from-prefix", help="where the firmware running now listens, if the update renames the node")
    a = p.parse_args()
    path = a.image or os.path.join(ROOT, "build", "study_room_mcuboot/mcuboot.bin" if a.bootloader else
                                   "study_room_node/study_room.signed.bin")
    image = open(path, "rb").read()
    conf = open(os.path.join(APP, "keys", "ota.conf")).read()
    key = bytes.fromhex(re.search(r'^CONFIG_APP_OTA_KEY="([0-9a-fA-F]{64})"', conf, re.M).group(1))
    s = Sender(key, image, b"B" if a.bootloader else b"A")
    new = None
    if not a.bootloader:
        if image[:4] != b"\x3d\xb8\xf3\x96":
            raise SystemExit("not a signed MCUboot image: " + path)
        new = "%d.%d.%d" % struct.unpack("<BBH", image[20:24])
    print("%s, %d bytes%s" % (os.path.relpath(path), len(image), ", version " + new if new else ""), flush=True)

    old = a.from_prefix or a.prefix
    cmd, st, state = old + "/ota/cmd", old + "/ota/st", a.prefix + "/state"
    m, t0, shown = None, time.time(), -1
    last_rx = time.time()
    next_hello, t_start = 0, 0
    while not s.done:
        try:
            if m is None:
                m = Mqtt(a.broker, 8883)
                m.subscribe(st)
            if s.k_mac is None and time.time() >= next_hello:
                s.error = None
                m.publish(cmd, s.hello())
                next_hello = time.time() + 0.7  # the node is online for a few seconds every 5 min only
            topic, msg = m.message(0.5)
            if msg:
                last_rx = time.time()
                out = s.feed(msg)
                if out:
                    m.publish(cmd, out)
                    if out[:1] == b"S":
                        t_start = time.time()
                        print("node runs", s.fw, flush=True)
            elif s.k_mac and s.off == 0 and time.time() - last_rx > 5 and time.time() - t_start < 60:
                m.publish(cmd, s.start())  # the start message got lost
        except (OSError, ConnectionError) as e:
            print("connection lost (%s), trying again" % e, flush=True)
            m = None
            time.sleep(2)
        if s.error and s.error != "t":
            raise SystemExit("FAILED: " + ERRORS.get(s.error, s.error))
        pct = s.off * 100 // len(image)
        if pct // 10 != shown and s.k_mac:
            shown = pct // 10
            print("%3d %%  %.0f s" % (pct, time.time() - t0), flush=True)
        if time.time() - last_rx > (200 if s.k_mac else 700):
            raise SystemExit("FAILED: no answer from the node" + (" (offline, or a different OTA key)" if not s.k_mac else ""))
    print("transferred and checked in %.0f s, the node restarts" % (time.time() - t0), flush=True)

    # Online again, and with which firmware? The retained state of before the restart does not count.
    end, t1 = time.time() + 420, time.time()
    m = None
    while time.time() < end:
        try:
            if m is None:
                m = Mqtt(a.broker, 8883)
                m.subscribe(state)
            topic, msg = m.message(5)
        except (OSError, ConnectionError):
            m = None
            time.sleep(2)
            continue
        if not msg:
            continue
        d = json.loads(msg)
        if d.get("uptime_s", 1e9) <= time.time() - t1 + 2:
            print("online after %.0f s with firmware %s, uptime %d s" % (time.time() - t1, d.get("fw"), d["uptime_s"]))
            if new and d.get("fw") != new:
                raise SystemExit("FAILED: the node went back to %s" % d.get("fw"))
            print("OK")
            return
    raise SystemExit("FAILED: not online within 7 min")


if __name__ == "__main__":
    main()
