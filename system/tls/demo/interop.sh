#!/bin/sh
# Interoperability test: the Rattle TLS client (tls/demo) against `openssl s_server`, restricted
# to TLS 1.3, TLS_CHACHA20_POLY1305_SHA256 and X25519, with a throwaway self-signed certificate.
# The server runs with -rev: it answers each line with the line reversed.
#   tests: 1. a full handshake and application data both ways;
#          2. the same with the server's bytes passed on 7 at a time (records and handshake
#             messages split across reads);
#          3. the record carrying the server's Finished corrupted (record 5 of OpenSSL 3.5's
#             flight: ServerHello, change_cipher_spec, EncryptedExtensions, Certificate,
#             CertificateVerify, Finished; FINISHED_RECORD overrides): the client must refuse it
#             (bad_record_mac, alert 20) and never report a connection;
#          4. the server's application data record corrupted (record 8, after two
#             NewSessionTickets; DATA_RECORD overrides): refused likewise.
# Usage: interop.sh DEMO-BINARY WORKDIR [PORT]  (PORT: the server's port on 127.0.0.1; by default a
# free one, chosen at run time, so that runs at once from several worktrees do not collide)
set -eu
demo=$1
work=$2
port=${3:-$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
openssl req -x509 -newkey ed25519 -keyout "$work/key.pem" -out "$work/cert.pem" -days 1 -nodes \
    -subj "/CN=localhost" 2>/dev/null
fails=0
run() {
    label=$1; shift
    want=$1; shift
    openssl s_server -accept "127.0.0.1:$port" -key "$work/key.pem" -cert "$work/cert.pem" \
        -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519 -rev -naccept 1 \
        >"$work/server-$label.log" 2>&1 &
    server=$!
    sleep 0.5
    set +e
    python3 -I "$here/bridge.py" "$port" "$demo" "$@" 2>"$work/client-$label.log"
    status=$?
    set -e
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    echo "== $label: exit $status (want $want)"
    sed 's/^/   /' "$work/client-$label.log"
    if [ "$status" != "$want" ]; then fails=$((fails + 1)); fi
}
run handshake 0 -- localhost "hello from rattle"
grep -q "received: elttar morf olleh" "$work/client-handshake.log" || { echo "   (reversed line not received)"; fails=$((fails + 1)); }
run trickle 0 trickle -- localhost "in pieces"
grep -q "received: seceip ni" "$work/client-trickle.log" || fails=$((fails + 1))
run bad-finished 1 record:${FINISHED_RECORD:-5} -- localhost "hello"
grep -q "failed, sent alert 020" "$work/client-bad-finished.log" || fails=$((fails + 1))
if grep -q "connected" "$work/client-bad-finished.log"; then echo "   (connected despite corruption)"; fails=$((fails + 1)); fi
run bad-data 1 record:${DATA_RECORD:-8} -- localhost "hello"
grep -q "failed, sent alert 020" "$work/client-bad-data.log" || fails=$((fails + 1))
echo "failures: $fails"
[ "$fails" = 0 ]
