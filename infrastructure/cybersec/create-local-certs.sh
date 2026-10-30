#!/bin/sh
set -eu

umask 077
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
OUTPUT_DIR=${1:-"$SCRIPT_DIR/tls"}

valid_pair() {
    directory=$1

    [ -s "$directory/ca.crt" ] &&
    [ -s "$directory/ca.key" ] &&
    [ -s "$directory/edge.crt" ] &&
    [ -s "$directory/edge.key" ] &&
    openssl x509 -in "$directory/ca.crt" -noout \
        -checkend 604800 >/dev/null 2>&1 &&
    openssl x509 -in "$directory/edge.crt" -noout \
        -checkend 604800 >/dev/null 2>&1 &&
    openssl x509 -in "$directory/ca.crt" -noout \
        -ext basicConstraints 2>/dev/null | grep -q 'CA:TRUE' &&
    openssl x509 -in "$directory/edge.crt" -noout \
        -ext basicConstraints 2>/dev/null | grep -q 'CA:FALSE' &&
    openssl verify -CAfile "$directory/ca.crt" -check_ss_sig \
        "$directory/ca.crt" >/dev/null 2>&1 &&
    openssl verify -CAfile "$directory/ca.crt" -purpose sslserver \
        -verify_hostname localhost \
        "$directory/edge.crt" >/dev/null 2>&1 &&
    openssl verify -CAfile "$directory/ca.crt" -purpose sslserver \
        -verify_ip 127.0.0.1 \
        "$directory/edge.crt" >/dev/null 2>&1 &&
    [ "$(openssl x509 -in "$directory/ca.crt" \
        -pubkey -noout 2>/dev/null)" = \
      "$(openssl pkey -in "$directory/ca.key" \
        -pubout 2>/dev/null)" ] &&
    [ "$(openssl x509 -in "$directory/edge.crt" \
        -pubkey -noout 2>/dev/null)" = \
      "$(openssl pkey -in "$directory/edge.key" \
        -pubout 2>/dev/null)" ]
}

set_permissions() {
    chmod 700 "$1"
    chmod 600 "$1/ca.key"

    # These files are individually mounted into the non-root WAF container.
    chmod 644 "$1/ca.crt" "$1/edge.crt" "$1/edge.key"
}

if [ -e "$OUTPUT_DIR" ]; then
    valid_pair "$OUTPUT_DIR" || {
        echo "Existing TLS directory is incomplete, invalid, or expires within 7 days; nothing replaced." >&2
        exit 1
    }

    set_permissions "$OUTPUT_DIR"
    echo "Reusing valid certificates in $OUTPUT_DIR."
    exit 0
fi

mkdir -p "$(dirname -- "$OUTPUT_DIR")"
WORK_DIR=$(mktemp -d "$(dirname -- "$OUTPUT_DIR")/.certificates.XXXXXX")
trap 'rm -rf -- "$WORK_DIR"' EXIT HUP INT TERM

# Create the local Certificate Authority.
openssl genpkey -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out "$WORK_DIR/ca.key"

openssl req -x509 -new \
    -key "$WORK_DIR/ca.key" \
    -sha256 \
    -days 3650 \
    -out "$WORK_DIR/ca.crt" \
    -subj "/CN=Nightflex Local Development CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash"

# Create the HTTPS server key and request.
openssl genpkey -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out "$WORK_DIR/edge.key"

openssl req -new \
    -key "$WORK_DIR/edge.key" \
    -out "$WORK_DIR/edge.csr" \
    -subj "/CN=localhost"

{
    printf '%s\n' \
        'subjectAltName=DNS:localhost,IP:127.0.0.1' \
        'basicConstraints=critical,CA:FALSE' \
        'keyUsage=critical,digitalSignature,keyEncipherment' \
        'extendedKeyUsage=serverAuth' \
        'subjectKeyIdentifier=hash' \
        'authorityKeyIdentifier=keyid,issuer'
} > "$WORK_DIR/edge.ext"

# Sign the server certificate with the local CA.
openssl x509 -req \
    -in "$WORK_DIR/edge.csr" \
    -CA "$WORK_DIR/ca.crt" \
    -CAkey "$WORK_DIR/ca.key" \
    -CAcreateserial \
    -out "$WORK_DIR/edge.crt" \
    -days 90 \
    -sha256 \
    -extfile "$WORK_DIR/edge.ext"

rm -f -- \
    "$WORK_DIR/edge.csr" \
    "$WORK_DIR/edge.ext" \
    "$WORK_DIR/ca.srl" \
    "$WORK_DIR/ca.crt.srl"

valid_pair "$WORK_DIR" || {
    echo "Certificate validation failed; nothing installed." >&2
    exit 1
}

set_permissions "$WORK_DIR"

mv -T -n -- "$WORK_DIR" "$OUTPUT_DIR"

[ ! -e "$WORK_DIR" ] || {
    echo "TLS directory appeared during generation; nothing replaced." >&2
    exit 1
}

trap - EXIT HUP INT TERM

echo "Local CA and localhost certificate created in $OUTPUT_DIR."
echo "Never commit tls/ or share ca.key."