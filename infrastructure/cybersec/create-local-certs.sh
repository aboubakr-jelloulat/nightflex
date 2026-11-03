#!/bin/sh
set -eu

umask 077
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
OUTPUT_DIR=${1:-"$SCRIPT_DIR/tls"}
# TRUSTED_CA_PATH=/usr/local/share/ca-certificates/nightflex-local-development-ca.crt
NSS_DATABASE="$HOME/.pki/nssdb"
NSS_CERTIFICATE_NAME="Nightflex Local Development CA"

install_nss_tools_if_needed() {
    if command -v certutil >/dev/null 2>&1; then
        return
    fi

    if command -v apt-get >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1; then
        echo "Installing libnss3-tools so Chrome can trust the local CA..."
        sudo apt-get install -y libnss3-tools
        return
    fi

    if command -v dnf >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1; then
        echo "Installing nss-tools so Chrome can trust the local CA..."
        sudo dnf install -y nss-tools
        return
    fi

    echo "certutil (from libnss3-tools) is required to configure Chrome trust." >&2
    exit 1
}

trust_ca() {
    certificate=$1

    if command -v update-ca-trust >/dev/null 2>&1; then
        TRUSTED_CA_DIR="/etc/pki/ca-trust/source/anchors"
        REFRESH_CA_COMMAND="update-ca-trust"
    elif command -v update-ca-certificates >/dev/null 2>&1; then
        TRUSTED_CA_DIR="/usr/local/share/ca-certificates"
        REFRESH_CA_COMMAND="update-ca-certificates"
    else
        echo "Error: No supported CA trust-store command found." >&2
        exit 1
    fi

    TRUSTED_CA_PATH="$TRUSTED_CA_DIR/nightflex-local-development-ca.crt"

    # The system store covers command-line clients and Chrome versions that use
    # the OS verifier. This asks for sudo only when the CA changes.
    # if ! cmp -s "$certificate" "$TRUSTED_CA_PATH" 2>/dev/null; then
        # sudo install -m 644 "$certificate" "$TRUSTED_CA_PATH"
        # sudo update-ca-certificates
    # fi

    if ! cmp -s "$certificate" "$TRUSTED_CA_PATH" 2>/dev/null; then
        sudo mkdir -p "$TRUSTED_CA_DIR"
        sudo install -m 644 "$certificate" "$TRUSTED_CA_PATH"
        sudo "$REFRESH_CA_COMMAND"
    fi

    # Chrome on Linux also reads the shared NSS database. This is equivalent to
    # importing the CA through Chrome settings, but is reproducible for peers.
    mkdir -p "$NSS_DATABASE"
    if [ ! -f "$NSS_DATABASE/cert9.db" ]; then
        certutil -N --empty-password -d "sql:$NSS_DATABASE"
    fi
    if certutil -L -d "sql:$NSS_DATABASE" -n "$NSS_CERTIFICATE_NAME" >/dev/null 2>&1; then
        certutil -D -d "sql:$NSS_DATABASE" -n "$NSS_CERTIFICATE_NAME"
    fi
    certutil -A -d "sql:$NSS_DATABASE" -n "$NSS_CERTIFICATE_NAME" -t "C,," -i "$certificate"
    certutil -V -d "sql:$NSS_DATABASE" -n "$NSS_CERTIFICATE_NAME" -u L >/dev/null
}

valid_pair() {
    directory=$1

    [ -s "$directory/ca.crt" ] &&
    [ -s "$directory/ca.key" ] &&
    [ -s "$directory/edge.crt" ] &&
    [ -s "$directory/edge.key" ] &&
    openssl x509 -in "$directory/ca.crt" -noout -checkend 604800 >/dev/null 2>&1 &&
    openssl x509 -in "$directory/edge.crt" -noout -checkend 604800 >/dev/null 2>&1 &&
    openssl x509 -in "$directory/ca.crt" -noout -ext basicConstraints 2>/dev/null | grep -q 'CA:TRUE' &&
    openssl x509 -in "$directory/edge.crt" -noout -ext basicConstraints 2>/dev/null | grep -q 'CA:FALSE' &&
    openssl verify -CAfile "$directory/ca.crt" -check_ss_sig "$directory/ca.crt" >/dev/null 2>&1 &&
    openssl verify -CAfile "$directory/ca.crt" -purpose sslserver -verify_hostname localhost "$directory/edge.crt" >/dev/null 2>&1 &&
    openssl verify -CAfile "$directory/ca.crt" -purpose sslserver -verify_ip 127.0.0.1 "$directory/edge.crt" >/dev/null 2>&1 &&
    [ "$(openssl x509 -in "$directory/ca.crt" -pubkey -noout 2>/dev/null)" = \
      "$(openssl pkey -in "$directory/ca.key" -pubout 2>/dev/null)" ] &&
    [ "$(openssl x509 -in "$directory/edge.crt" -pubkey -noout 2>/dev/null)" = \
      "$(openssl pkey -in "$directory/edge.key" -pubout 2>/dev/null)" ]
}

set_permissions() {
    chmod 700 "$1"
    chmod 600 "$1/ca.key"
    chmod 644 "$1/ca.crt" "$1/edge.crt" "$1/edge.key"
}

install_nss_tools_if_needed

if [ -e "$OUTPUT_DIR" ]; then
    valid_pair "$OUTPUT_DIR" || {
        echo "Existing TLS directory is incomplete, invalid, or expires within 7 days; nothing replaced." >&2
        exit 1
    }

    set_permissions "$OUTPUT_DIR"
    trust_ca "$OUTPUT_DIR/ca.crt"
    echo "Reusing valid certificates in $OUTPUT_DIR; the CA is trusted locally."
    exit 0
fi

mkdir -p "$(dirname -- "$OUTPUT_DIR")"
WORK_DIR=$(mktemp -d "$(dirname -- "$OUTPUT_DIR")/.certificates.XXXXXX")
cleanup() {
    rm -f -- "$WORK_DIR/ca.key" "$WORK_DIR/ca.crt" "$WORK_DIR/edge.key" \
        "$WORK_DIR/edge.csr" "$WORK_DIR/edge.crt" "$WORK_DIR/edge.ext" \
        "$WORK_DIR/ca.srl" "$WORK_DIR/ca.crt.srl"
    rmdir "$WORK_DIR" 2>/dev/null || true
}
trap cleanup EXIT HUP INT TERM

openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$WORK_DIR/ca.key"
openssl req -x509 -new -key "$WORK_DIR/ca.key" -sha256 -days 3650 -out "$WORK_DIR/ca.crt" \
    -subj "/CN=Nightflex Local Development CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash"

openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$WORK_DIR/edge.key"
openssl req -new -key "$WORK_DIR/edge.key" -out "$WORK_DIR/edge.csr" -subj "/CN=localhost"

{
    printf '%s\n' \
        'subjectAltName=DNS:localhost,IP:127.0.0.1' \
        'basicConstraints=critical,CA:FALSE' \
        'keyUsage=critical,digitalSignature,keyEncipherment' \
        'extendedKeyUsage=serverAuth' \
        'subjectKeyIdentifier=hash' \
        'authorityKeyIdentifier=keyid,issuer'
} > "$WORK_DIR/edge.ext"

openssl x509 -req -in "$WORK_DIR/edge.csr" -CA "$WORK_DIR/ca.crt" -CAkey "$WORK_DIR/ca.key" \
    -CAcreateserial -out "$WORK_DIR/edge.crt" -days 90 -sha256 -extfile "$WORK_DIR/edge.ext"

rm -f -- "$WORK_DIR/edge.csr" "$WORK_DIR/edge.ext" "$WORK_DIR/ca.srl" "$WORK_DIR/ca.crt.srl"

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
trust_ca "$OUTPUT_DIR/ca.crt"

echo "Local CA and localhost certificate created in $OUTPUT_DIR and trusted by Chrome."
echo "Restart Chrome, then open https://localhost:8443."
