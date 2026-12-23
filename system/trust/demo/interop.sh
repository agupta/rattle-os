#!/bin/sh
# Interoperability tests: the authenticated client (trust/demo) against `openssl s_server`
# (TLS 1.3, TLS_CHACHA20_POLY1305_SHA256, X25519, -rev: each line comes back reversed), with RSA
# certificates made here on the spot by `openssl`: a root, an intermediate under it and leaves
# under that. The client trusts only the root (DER) and reads the time from the system clock.
#   1. good: leaf for localhost, chain leaf + intermediate; authenticated, data both ways
#   2. good, the server's bytes passed on 7 at a time
#   3. good, the root sent along (leaf + intermediate + root): the root is dropped
#   4. wrong host: the client asks for evil.test               -> bad_certificate (42)
#   5. expired leaf (valid only during 2020)                    -> bad_certificate (42)
#   6. unknown root: a second root with the same name           -> bad_certificate (42)
#   7. the CertificateVerify signed again by a different RSA key over the right content, and the
#      server's Finished recomputed to match (bridge.py resign, via s_server's key log): the
#      signature check fails                                    -> decrypt_error (51), no connection
#   8. control for 7: the same rewriting, signed with the leaf's own key: authenticated (then
#      the server, whose transcript differs, can't read our Finished)
#   9. the server's Finished verify_data flipped, the record encrypted again
#                                                               -> decrypt_error (51), no connection
# Usage: interop.sh DEMO-BINARY WORKDIR [PORT]
set -eu
demo=$1
work=$2
port=${3:-48543}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
cd "$work"
ca() {  # ca NAME SUBJECT ISSUER EXT [x509 options]: a certificate NAME.pem with key NAME.key
    name=$1 subj=$2 issuer=$3 ext=$4
    shift 4
    openssl req -new -newkey rsa:2048 -keyout $name.key -out $name.csr -nodes -subj "$subj" 2>/dev/null
    printf "$ext" >$name.ext
    if [ "$issuer" = self ]; then
        openssl x509 -req -in $name.csr -key $name.key -out $name.pem -extfile $name.ext -sha256 "$@" 2>/dev/null
    else
        openssl x509 -req -in $name.csr -CA $issuer.pem -CAkey $issuer.key -out $name.pem -extfile $name.ext -sha256 "$@" 2>/dev/null
    fi
}
CA='basicConstraints=critical,CA:TRUE,pathlen:%s\nkeyUsage=critical,keyCertSign,cRLSign\n'
LEAF='basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nsubjectAltName=DNS:localhost\n'
ca root "/O=Rattle Interop/CN=Interop Root" self "$(printf "$CA" 1)" -days 2 -set_serial 1
ca inter "/O=Rattle Interop/CN=Interop Intermediate" root "$(printf "$CA" 0)" -days 2 -set_serial 2
ca leaf "/O=Rattle Interop/CN=localhost" inter "$LEAF" -days 2 -set_serial 3
ca old "/O=Rattle Interop/CN=localhost" inter "$LEAF" -not_before 20200101000000Z -not_after 20210101000000Z -set_serial 4
ca oroot "/O=Rattle Interop/CN=Interop Root" self "$(printf "$CA" 1)" -days 2 -set_serial 5
ca ointer "/O=Rattle Interop/CN=Interop Intermediate" oroot "$(printf "$CA" 0)" -days 2 -set_serial 6
ca oleaf "/O=Rattle Interop/CN=localhost" ointer "$LEAF" -days 2 -set_serial 7
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out other.key 2>/dev/null
openssl x509 -in root.pem -outform der -out root.der
cat inter.pem root.pem >inter-root.pem
fails=0
run() {  # run LABEL WANT-STATUS CERT KEY CHAIN MODE HOST
    label=$1 want=$2 cert=$3 key=$4 chain=$5 mode=$6 host=$7
    rm -f keylog-$label.txt
    openssl s_server -accept "127.0.0.1:$port" -cert $cert -key $key -cert_chain $chain \
        -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519 -rev -naccept 1 \
        -keylogfile keylog-$label.txt >server-$label.log 2>&1 &
    server=$!
    sleep 0.5
    set +e
    if [ -n "$mode" ]; then
        python3 -I "$here/bridge.py" "$port" "$demo" "$mode" -- root.der "$host" "hello from rattle" 2>client-$label.log
    else
        python3 -I "$here/bridge.py" "$port" "$demo" -- root.der "$host" "hello from rattle" 2>client-$label.log
    fi
    status=$?
    set -e
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    echo "== $label: exit $status (want $want)"
    sed 's/^/   /' client-$label.log
    if [ "$status" != "$want" ]; then fails=$((fails + 1)); fi
}
expect() {  # expect LABEL TEXT: the client's log has TEXT
    grep -q "$2" client-$1.log || { echo "   (missing: $2)"; fails=$((fails + 1)); }
}
refuse() {  # refuse LABEL: the client never reported a connection
    if grep -q "connected" client-$1.log; then echo "   (connected)"; fails=$((fails + 1)); fi
}
run good 0 leaf.pem leaf.key inter.pem "" localhost
expect good "server authenticated"
expect good "received: elttar morf olleh"
run trickle 0 leaf.pem leaf.key inter.pem trickle localhost
expect trickle "received: elttar morf olleh"
run with-root 0 leaf.pem leaf.key inter-root.pem "" localhost
expect with-root "received: elttar morf olleh"
run wrong-host 1 leaf.pem leaf.key inter.pem "" evil.test
expect wrong-host "failed, sent alert 042"
refuse wrong-host
run expired 1 old.pem old.key inter.pem "" localhost
expect expired "failed, sent alert 042"
refuse expired
run unknown-root 1 oleaf.pem oleaf.key ointer.pem "" localhost
expect unknown-root "failed, sent alert 042"
refuse unknown-root
run other-key 1 leaf.pem leaf.key inter.pem "resign:other.key:keylog-other-key.txt" localhost
expect other-key "signed again with other.key"
expect other-key "failed, sent alert 051"
refuse other-key
run own-key 1 leaf.pem leaf.key inter.pem "resign:leaf.key:keylog-own-key.txt" localhost
expect own-key "signed again with leaf.key"
expect own-key "connected, server authenticated"
run bad-finished 1 leaf.pem leaf.key inter.pem "badfin:keylog-bad-finished.txt" localhost
expect bad-finished "flipped the last byte of the Finished"
expect bad-finished "failed, sent alert 051"
refuse bad-finished
echo "failures: $fails"
[ "$fails" = 0 ]
