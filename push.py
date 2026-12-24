"""Web push: a message to a phone whose page is closed (RFC 8291 and RFC 8292). Needs the `cryptography` package; without it the rest of the app works."""
import base64
import json
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import store

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    READY = True
except ImportError:
    READY = False

# Only the push services of the browsers: anyone can subscribe, and this server must not be made to call other addresses.
SERVICES = re.compile(r"(fcm\.googleapis\.com|[\w-]+\.push\.apple\.com|updates\.push\.services\.mozilla\.com|[\w.-]+\.notify\.windows\.com)")


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def raw(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def point(key):
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def server_key():
    f = store.DATA / "vapid.pem"
    if not f.exists():
        k = ec.generate_private_key(ec.SECP256R1())
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return serialization.load_pem_private_key(f.read_bytes(), None)


def public_key():
    return b64(point(server_key().public_key())) if READY else None


def derive(secret, salt, info, n):
    return HKDF(hashes.SHA256(), n, salt, info).derive(secret)


def seal(data, p256dh, auth):
    theirs, mine, salt = raw(p256dh), ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
    ours = point(mine.public_key())
    shared = mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    ikm = derive(shared, raw(auth), b"WebPush: info\0" + theirs + ours, 32)
    key, nonce = derive(ikm, salt, b"Content-Encoding: aes128gcm\0", 16), derive(ikm, salt, b"Content-Encoding: nonce\0", 12)
    return salt + struct.pack("!IB", 4096, len(ours)) + ours + AESGCM(key).encrypt(nonce, data + b"\x02", None)


def passport(endpoint):
    key, u = server_key(), urlsplit(endpoint)
    body = ".".join(b64(json.dumps(x).encode()) for x in ({"typ": "JWT", "alg": "ES256"}, {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 43200, "sub": "mailto:noreply@example.com"}))
    r, s = utils.decode_dss_signature(key.sign(body.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={body}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={b64(point(key.public_key()))}"


def subscribe(b, customer=None):
    u = urlsplit(str(b.get("endpoint")))
    if not READY or u.scheme != "https" or not SERVICES.fullmatch(u.netloc):
        raise store.Bad("This browser can't receive notices.")
    try:
        ok = len(raw(b["p256dh"])) == 65 and len(raw(b["auth"])) == 16
    except (KeyError, TypeError, ValueError):
        ok = False
    if not ok:
        raise store.Bad("This browser can't receive notices.")
    with store.db() as c:
        c.execute("insert or replace into push values(?,?,?,?)", (b["endpoint"], b["p256dh"], b["auth"], customer))
        c.execute("delete from push where customer is ? and rowid not in (select rowid from push where customer is ? order by rowid desc limit 5)", (customer, customer))
    return {}


def tell(customer, title, body, url):
    """customer None is the shop. Returns at once; sending happens beside it."""
    if READY:
        threading.Thread(target=send_all, args=(customer, title, body, url), daemon=True).start()


def send_all(customer, title, body, url):
    with store.db() as c:
        to = store.rows(c, "select * from push where customer is ?", customer)
    for p in to:
        try:
            req = urllib.request.Request(p["endpoint"], seal(json.dumps({"title": title, "body": body, "url": url}).encode(), p["p256dh"], p["auth"]),
                                         {"Authorization": passport(p["endpoint"]), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "43200", "Urgency": "high"})
            urllib.request.urlopen(req, timeout=15).close()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):   # the phone unsubscribed
                with store.db() as c:
                    c.execute("delete from push where endpoint=?", (p["endpoint"],))
            else:
                print("push refused:", e.code, flush=True)
        except (OSError, ValueError) as e:
            print("push failed:", type(e).__name__, flush=True)
