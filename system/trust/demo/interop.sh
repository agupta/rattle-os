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
# ECDSA (P-256 keys, ecdsa-with-SHA256 certificate signatures, ecdsa_secp256r1_sha256 CertificateVerify):
#  10. good: P-256 root, intermediate and leaf; authenticated, data both ways
#  11. mixed: an RSA leaf signed (ECDSA) by a P-256 intermediate under the RSA root
#  12. mixed: a P-256 leaf signed (RSA) by an RSA intermediate under the P-256 root
#  13. wrong host                                               -> bad_certificate (42)
#  14. unknown P-256 root with the same name                    -> bad_certificate (42)
#  15. a P-384 leaf key under the P-256 intermediate: the server signs its CertificateVerify
#      with ecdsa_secp384r1_sha384: authenticated (refused before P-384 was wired in)
#  16. the CertificateVerify signed again by a different P-256 key   -> decrypt_error (51)
#  17. control for 16: signed again with the leaf's own key: authenticated
#  18. an RSA leaf's CertificateVerify replaced by an ecdsa_secp256r1_sha256 signature (P-256
#      key): the scheme does not match the key                  -> decrypt_error (51)
# SHA-384 and SHA-512 (sha384/512WithRSAEncryption and ecdsa-with-SHA384 certificate signatures,
# rsa_pss_rsae_sha384/512 CertificateVerify, forced with s_server -sigalgs):
#  19. RSA root, intermediate and leaf all signed with SHA-384; rsa_pss_rsae_sha384
#  20. the same with SHA-512; rsa_pss_rsae_sha512
#  21. P-256 root, intermediate and leaf signed with ecdsa-with-SHA384; ecdsa_secp256r1_sha256
#  22. the SHA-384 chain, CertificateVerify signed again (rsa_pss_rsae_sha384) by another RSA key
#      over the right content                                  -> decrypt_error (51)
#  23. a root with serial number 0 (a trust anchor x509 reads only with parse_anchor), the
#      ordinary chain under it: authenticated
#  24. an all-P-384 chain (root, intermediate, leaf) signed with ecdsa-with-SHA384,
#      ecdsa_secp384r1_sha384: authenticated
#  25. the P-384 leaf's CertificateVerify signed again by another P-384 key -> decrypt_error (51)
# Path building (wave 9): `xroot` is the root's name and key certified by `outside`, a root the
# client does not trust (the shape of example.com's chain):
#  26. chain leaf + intermediate + xroot, anchor root: authenticated (refused before wave 9)
#  27. the same chain, anchor outside: authenticated through the cross-signature
#  28. leaf + intermediate + xroot + outside, anchor root: authenticated
#  29. the fake chain under the second root with the same name (6), with xroot sent above it
#                                                               -> bad_certificate (42)
#  30. anchor: the root's name and key self-signed again with pathlen 0; chain leaf +
#      intermediate + xroot: the anchor's own constraint refuses it  -> bad_certificate (42)
#  31. (wave 9) a P-256 leaf signed ecdsa-with-SHA256 by the P-384 intermediate: authenticated
#      (refused before wave 9)
# Usage: interop.sh DEMO-BINARY WORKDIR [PORT]  (PORT: the server's port on 127.0.0.1; by default a
# free one, chosen at run time, so that runs at once from several worktrees do not collide)
set -eu
demo=$1
work=$2
port=${3:-$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
cd "$work"
ca() {  # ca NAME SUBJECT ISSUER EXT [x509 options]: a certificate NAME.pem with key NAME.key
    name=$1 subj=$2 issuer=$3 ext=$4
    shift 4
    openssl req -new -newkey ${newkey:-rsa:2048} ${keyopt:-} -keyout $name.key -out $name.csr -nodes -subj "$subj" 2>/dev/null
    printf "$ext" >$name.ext
    if [ "$issuer" = self ]; then
        openssl x509 -req -in $name.csr -key $name.key -out $name.pem -extfile $name.ext -${md:-sha256} "$@" 2>/dev/null
    else
        openssl x509 -req -in $name.csr -CA $issuer.pem -CAkey $issuer.key -out $name.pem -extfile $name.ext -${md:-sha256} "$@" 2>/dev/null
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
# P-256 certificates; `eroot2` is a second root with the same name as `eroot`
P256="-pkeyopt ec_paramgen_curve:P-256"
newkey=ec keyopt=$P256 ca eroot "/O=Rattle Interop/CN=Interop EC Root" self "$(printf "$CA" 1)" -days 2 -set_serial 11
newkey=ec keyopt=$P256 ca einter "/O=Rattle Interop/CN=Interop EC Intermediate" eroot "$(printf "$CA" 0)" -days 2 -set_serial 12
newkey=ec keyopt=$P256 ca eleaf "/O=Rattle Interop/CN=localhost" einter "$LEAF" -days 2 -set_serial 13
newkey=ec keyopt=$P256 ca eroot2 "/O=Rattle Interop/CN=Interop EC Root" self "$(printf "$CA" 1)" -days 2 -set_serial 14
newkey=ec keyopt=$P256 ca einter2 "/O=Rattle Interop/CN=Interop EC Intermediate" eroot2 "$(printf "$CA" 0)" -days 2 -set_serial 15
newkey=ec keyopt=$P256 ca eleaf2 "/O=Rattle Interop/CN=localhost" einter2 "$LEAF" -days 2 -set_serial 16
newkey=ec keyopt="-pkeyopt ec_paramgen_curve:P-384" ca p384 "/O=Rattle Interop/CN=localhost" einter "$LEAF" -days 2 -set_serial 17
# mixed: a P-256 intermediate under the RSA root with an RSA leaf, an RSA intermediate under the
# P-256 root with a P-256 leaf
newkey=ec keyopt=$P256 ca minter "/O=Rattle Interop/CN=Interop Mixed Intermediate" root "$(printf "$CA" 0)" -days 2 -set_serial 18
ca mleaf "/O=Rattle Interop/CN=localhost" minter "$LEAF" -days 2 -set_serial 19
ca rinter "/O=Rattle Interop/CN=Interop RSA Intermediate" eroot "$(printf "$CA" 0)" -days 2 -set_serial 20
newkey=ec keyopt=$P256 ca rleaf "/O=Rattle Interop/CN=localhost" rinter "$LEAF" -days 2 -set_serial 21
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out eother.key 2>/dev/null
# SHA-384 and SHA-512 chains (RSA), and a P-256 chain with ecdsa-with-SHA384
md=sha384 ca root384 "/O=Rattle Interop/CN=Interop Root 384" self "$(printf "$CA" 1)" -days 2 -set_serial 31
md=sha384 ca inter384 "/O=Rattle Interop/CN=Interop Intermediate 384" root384 "$(printf "$CA" 0)" -days 2 -set_serial 32
md=sha384 ca leaf384 "/O=Rattle Interop/CN=localhost" inter384 "$LEAF" -days 2 -set_serial 33
md=sha512 ca root512 "/O=Rattle Interop/CN=Interop Root 512" self "$(printf "$CA" 1)" -days 2 -set_serial 34
md=sha512 ca inter512 "/O=Rattle Interop/CN=Interop Intermediate 512" root512 "$(printf "$CA" 0)" -days 2 -set_serial 35
md=sha512 ca leaf512 "/O=Rattle Interop/CN=localhost" inter512 "$LEAF" -days 2 -set_serial 36
md=sha384 newkey=ec keyopt=$P256 ca eroot384 "/O=Rattle Interop/CN=Interop EC Root 384" self "$(printf "$CA" 1)" -days 2 -set_serial 37
md=sha384 newkey=ec keyopt=$P256 ca einter384 "/O=Rattle Interop/CN=Interop EC Intermediate 384" eroot384 "$(printf "$CA" 0)" -days 2 -set_serial 38
md=sha384 newkey=ec keyopt=$P256 ca eleaf384 "/O=Rattle Interop/CN=localhost" einter384 "$LEAF" -days 2 -set_serial 39
openssl x509 -in root384.pem -outform der -out root384.der
openssl x509 -in root512.pem -outform der -out root512.der
openssl x509 -in eroot384.pem -outform der -out eroot384.der
P384="-pkeyopt ec_paramgen_curve:P-384"
md=sha384 newkey=ec keyopt=$P384 ca proot "/O=Rattle Interop/CN=Interop P-384 Root" self "$(printf "$CA" 1)" -days 2 -set_serial 41
md=sha384 newkey=ec keyopt=$P384 ca pinter "/O=Rattle Interop/CN=Interop P-384 Intermediate" proot "$(printf "$CA" 0)" -days 2 -set_serial 42
md=sha384 newkey=ec keyopt=$P384 ca pleaf "/O=Rattle Interop/CN=localhost" pinter "$LEAF" -days 2 -set_serial 43
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -out pother.key 2>/dev/null
newkey=ec keyopt=$P256 ca pleaf256 "/O=Rattle Interop/CN=localhost" pinter "$LEAF" -days 2 -set_serial 44
openssl x509 -in proot.pem -outform der -out proot.der
# the root again with serial number 0, same name and key (openssl x509 -set_serial 0)
openssl x509 -req -in root.csr -key root.key -out root0.pem -extfile root.ext -sha256 -days 2 -set_serial 0 2>/dev/null
openssl x509 -in root0.pem -outform der -out root0.der
openssl x509 -in eroot.pem -outform der -out eroot.der
openssl x509 -in root.pem -outform der -out root.der
cat inter.pem root.pem >inter-root.pem
# path building: an outside root, the root cross-signed by it, and the root with pathlen 0
ca outside "/O=Rattle Interop/CN=Interop Outside Root" self "$(printf "$CA" 2)" -days 2 -set_serial 51
openssl x509 -req -in root.csr -CA outside.pem -CAkey outside.key -out xroot.pem -extfile root.ext -sha256 -days 2 -set_serial 52 2>/dev/null
printf "$CA" 0 >root-pl0.ext
openssl x509 -req -in root.csr -key root.key -out root-pl0.pem -extfile root-pl0.ext -sha256 -days 2 -set_serial 53 2>/dev/null
openssl x509 -in root-pl0.pem -outform der -out root-pl0.der
openssl x509 -in outside.pem -outform der -out outside.der
cat inter.pem xroot.pem >inter-xroot.pem
cat inter.pem xroot.pem outside.pem >inter-xroot-outside.pem
cat ointer.pem xroot.pem >ointer-xroot.pem
fails=0
run() {  # run LABEL WANT-STATUS CERT KEY CHAIN MODE HOST [ANCHOR]
    label=$1 want=$2 cert=$3 key=$4 chain=$5 mode=$6 host=$7 anchor=${8:-root.der}
    rm -f keylog-$label.txt
    openssl s_server -accept "127.0.0.1:$port" -cert $cert -key $key -cert_chain $chain ${sigalgs:+-sigalgs $sigalgs} \
        -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519 -rev -naccept 1 \
        -keylogfile keylog-$label.txt >server-$label.log 2>&1 &
    server=$!
    sleep 0.5
    set +e
    if [ -n "$mode" ]; then
        python3 -I "$here/bridge.py" "$port" "$demo" "$mode" -- $anchor "$host" "hello from rattle" 2>client-$label.log
    else
        python3 -I "$here/bridge.py" "$port" "$demo" -- $anchor "$host" "hello from rattle" 2>client-$label.log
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
run ec-good 0 eleaf.pem eleaf.key einter.pem "" localhost eroot.der
expect ec-good "server authenticated"
expect ec-good "received: elttar morf olleh"
run mixed-rsa-leaf 0 mleaf.pem mleaf.key minter.pem "" localhost root.der
expect mixed-rsa-leaf "received: elttar morf olleh"
run mixed-ec-leaf 0 rleaf.pem rleaf.key rinter.pem "" localhost eroot.der
expect mixed-ec-leaf "received: elttar morf olleh"
run ec-wrong-host 1 eleaf.pem eleaf.key einter.pem "" evil.test eroot.der
expect ec-wrong-host "failed, sent alert 042"
refuse ec-wrong-host
run ec-unknown-root 1 eleaf2.pem eleaf2.key einter2.pem "" localhost eroot.der
expect ec-unknown-root "failed, sent alert 042"
refuse ec-unknown-root
run p384-leaf 0 p384.pem p384.key einter.pem "" localhost eroot.der
expect p384-leaf "server authenticated"
expect p384-leaf "received: elttar morf olleh"
run ec-other-key 1 eleaf.pem eleaf.key einter.pem "resign:eother.key:keylog-ec-other-key.txt" localhost eroot.der
expect ec-other-key "signed again with eother.key"
expect ec-other-key "failed, sent alert 051"
refuse ec-other-key
run ec-own-key 1 eleaf.pem eleaf.key einter.pem "resign:eleaf.key:keylog-ec-own-key.txt" localhost eroot.der
expect ec-own-key "signed again with eleaf.key"
expect ec-own-key "connected, server authenticated"
run scheme-mismatch 1 leaf.pem leaf.key inter.pem "resign:eother.key:keylog-scheme-mismatch.txt" localhost
expect scheme-mismatch "signed again with eother.key"
expect scheme-mismatch "failed, sent alert 051"
refuse scheme-mismatch
sigalgs=rsa_pss_rsae_sha384 run sha384-chain 0 leaf384.pem leaf384.key inter384.pem "" localhost root384.der
expect sha384-chain "server authenticated"
expect sha384-chain "received: elttar morf olleh"
sigalgs=rsa_pss_rsae_sha512 run sha512-chain 0 leaf512.pem leaf512.key inter512.pem "" localhost root512.der
expect sha512-chain "received: elttar morf olleh"
run ec-sha384-chain 0 eleaf384.pem eleaf384.key einter384.pem "" localhost eroot384.der
expect ec-sha384-chain "received: elttar morf olleh"
sigalgs=rsa_pss_rsae_sha384 run sha384-other-key 1 leaf384.pem leaf384.key inter384.pem "resign:other.key:keylog-sha384-other-key.txt" localhost root384.der
expect sha384-other-key "signed again with other.key"
expect sha384-other-key "failed, sent alert 051"
refuse sha384-other-key
run serial0-root 0 leaf.pem leaf.key inter.pem "" localhost root0.der
expect serial0-root "received: elttar morf olleh"
run p384-chain 0 pleaf.pem pleaf.key pinter.pem "" localhost proot.der
expect p384-chain "server authenticated"
expect p384-chain "received: elttar morf olleh"
run p384-other-key 1 pleaf.pem pleaf.key pinter.pem "resign:pother.key:keylog-p384-other-key.txt" localhost proot.der
expect p384-other-key "signed again with pother.key"
expect p384-other-key "failed, sent alert 051"
refuse p384-other-key
run cross-signed 0 leaf.pem leaf.key inter-xroot.pem "" localhost
expect cross-signed "server authenticated"
expect cross-signed "received: elttar morf olleh"
run cross-outside 0 leaf.pem leaf.key inter-xroot.pem "" localhost outside.der
expect cross-outside "received: elttar morf olleh"
run cross-and-outside 0 leaf.pem leaf.key inter-xroot-outside.pem "" localhost
expect cross-and-outside "received: elttar morf olleh"
run fake-with-cross 1 oleaf.pem oleaf.key ointer-xroot.pem "" localhost
expect fake-with-cross "failed, sent alert 042"
refuse fake-with-cross
run anchor-pathlen 1 leaf.pem leaf.key inter-xroot.pem "" localhost root-pl0.der
expect anchor-pathlen "failed, sent alert 042"
refuse anchor-pathlen
run p384-sha256 0 pleaf256.pem pleaf256.key pinter.pem "" localhost proot.der
expect p384-sha256 "server authenticated"
expect p384-sha256 "received: elttar morf olleh"
echo "failures: $fails"
[ "$fails" = 0 ]
