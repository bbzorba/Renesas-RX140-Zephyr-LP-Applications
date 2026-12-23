#!/usr/bin/env python3
"""The real upload tool (tools/ota.py) against the real node code (ota_proto.c), with losses and attacks."""
import hashlib, hmac, importlib.util, os, random, subprocess, sys

D = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ota", os.path.join(D, "../tools/ota.py"))
ota = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(ota)
KEY = bytes(range(32))
checks = fails = 0


def check(ok, name):
    global checks, fails
    checks += 1
    if not ok:
        fails += 1
        print("FAIL", name)


class Node:
    def __init__(self, key=KEY):
        self.p = subprocess.Popen([os.path.join(D, "ota_host"), key.hex()], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)
        self.ms = 5000

    def do(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        out = []
        while (r := self.p.stdout.readline().strip()) != ".":
            if not r:
                raise SystemExit("node code crashed")
            out.append(r)
        return out

    def msg(self, m):
        self.ms += 20
        return [bytes.fromhex(r[2:]) for r in self.do("M %d %s" % (self.ms, m.hex()))]

    def tick(self, ms=3100):
        self.ms += ms
        return [bytes.fromhex(r[2:]) for r in self.do("T %d" % self.ms)]

    def state(self):
        f, b, a, h = self.do("Q")[0].split()[1:]
        return int(f), int(b), int(a), h


def run(node, s, loss=0.0, rng=random.Random(1), log=None, corrupt=False):
    """Transfers until done or stuck; every message is lost with probability loss."""
    out = node.msg(s.hello())
    for _ in range(20000):
        if s.done or s.error:
            break
        if not out:
            node.ms += 1100
            out = node.tick() if s.k_mac and node.state()[2] else node.msg(s.start() if s.k_mac else s.hello())
            continue
        nxt = []
        for m in out:
            r = s.feed(m) if rng.random() >= loss else None
            if r and log is not None:
                log.append(r)
            if r and corrupt and rng.random() < 0.2:
                i = rng.randrange(1, len(r))
                node.msg(r[:i] + bytes([r[i] ^ 1]) + r[i + 1:])
            if r and rng.random() >= loss:
                nxt += node.msg(r)
        out = nxt
    return s


def image(n):
    return random.Random(n).randbytes(n)


# crypto against Python's own
for n in (1, 511, 512, 513, 2048, 66000, 103 * 1024 + 7):
    img = image(n)
    node = Node()
    s = run(node, ota.Sender(KEY, img, b"A"))
    f, b, a, h = node.state()
    check(s.done and f == 1 and h == hashlib.sha256(img).hexdigest() and s.fw == "1.2.3", "clean transfer %d" % n)

for seed in range(6):
    img, node = image(20000 + seed), Node()
    s = run(node, ota.Sender(KEY, img, b"B"), 0.25, random.Random(seed), corrupt=True)
    f, b, a, h = node.state()
    check(s.done or f == 1, "lossy transfer %d" % seed)
    check(h == hashlib.sha256(img).hexdigest() and f == 1 and b == 1, "lossy image %d" % seed)

# wrong key: nothing is even erased
node = Node()
s = ota.Sender(bytes(32), image(5000), b"A")
r = node.msg(s.hello())
check(r and s.feed(r[0]) is None and s.k_mac is None and node.state()[1] == 0, "wrong key")

# replay of a complete recorded update
log, node, img = [], Node(), image(3000)
s = ota.Sender(KEY, img, b"A")
hello = s.hello()
run(node, s, log=log)
check(node.state()[0] == 1, "recorded update")
node.ms += 5000
r = node.msg(hello)
check(r and r[0][:1] == b"N", "node answers the old hello with a new nonce")
check(all(node.msg(m) == [] for m in log) and node.state()[:2] == (1, 1), "replay refused")

# the image does not travel in clear
check(not any(img[i:i + 16] in m for m in log for i in range(0, 2900, 16)), "encrypted")

# too large, empty
for bad in (106 * 1024, 0):
    node = Node()
    s = run(node, ota.Sender(KEY, bytes(bad), b"A"))
    check(s.error == "z" and node.state()[0] == 0, "size %d refused" % bad)

# wrong hash in an otherwise valid transfer
node, s = Node(), ota.Sender(KEY, image(2000), b"A")
r = s.feed(node.msg(s.hello())[0])
body = r[:6] + bytes(32)
out = node.msg(s.seal(body))
while out:
    m = s.feed(out[0])
    out = node.msg(m) if m else []
check(s.error == "h" and node.state()[0] == 0, "wrong hash refused")

# a stranger's hello does not disturb a transfer; the node gives up when the PC is gone
node, s = Node(), ota.Sender(KEY, image(5000), b"A")
out = node.msg(s.feed(node.msg(s.hello())[0]))
node.ms += 2000
check(node.msg(b"H" + bytes(16)) == [] and node.state()[2] == 1, "hello ignored while busy")
last = b""
for _ in range(70):
    for m in node.tick():
        last = m
check(last == b"Eg" and node.state()[2] == 0, "gives up")

# garbage
node, rng = Node(), random.Random(7)
for _ in range(3000):
    node.msg(rng.choice([b"H", b"S", b"D", b"X"]) + rng.randbytes(rng.choice([0, 1, 15, 16, 17, 53, 21, 532, 533, 600])))
check(node.state()[:2] == (0, 0), "garbage")

print("%d ota checks, %d failed" % (checks, fails))
sys.exit(fails != 0)
