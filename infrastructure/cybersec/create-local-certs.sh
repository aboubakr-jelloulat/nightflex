#!/bin/sh
set -eu

# Prepare the output folder on your machine.
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
CERT_DIR=${1:-"$SCRIPT_DIR/tls"}
mkdir -p "$CERT_DIR"
CERT_DIR=$(cd "$CERT_DIR" && pwd)
chmod 700 "$CERT_DIR"
IMAGE="ghcr.io/coreruleset/modsecurity-crs:4.30.0-nginx-202610180210@sha256:7698c48a41a43138ae317feeec964d1515b861cc1d9e50617bc1cdfe9f314e1d"

# Everything between the CONTAINER markers runs inside Docker.
docker run --rm -i --network none --cap-drop ALL \
    --security-opt no-new-privileges:true --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$CERT_DIR,dst=/certificates" \
    --entrypoint sh "$IMAGE" -s <<'CONTAINER'
set -eu
umask 077
cd /certificates

check_certificates() {
    openssl verify -CAfile ca.crt -purpose sslserver -verify_hostname localhost edge.crt
    openssl verify -CAfile ca.crt -purpose sslserver -verify_ip 127.0.0.1 edge.crt
    for name in ca edge; do
        certificate_key=$(openssl x509 -in "$name.crt" -pubkey -noout)
        private_key=$(openssl pkey -in "$name.key" -pubout)
        if [ "$certificate_key" != "$private_key" ]; then
            echo "The certificate and private key do not match: $name" >&2
            exit 1
        fi
    done
}

if [ -s ca.crt ] && [ -s ca.key ] && [ -s edge.crt ] && [ -s edge.key ]; then
    echo "Checking existing certificates."
else
    # Refuse partial state before creating any files.
    for file in ca.crt ca.key edge.crt edge.key; do
        if [ -e "$file" ] || [ -L "$file" ]; then
            echo "Incomplete certificates; inspect the existing files before continuing." >&2
            exit 1
        fi
    done
    # Create a local CA, then use it to sign the localhost certificate.
    openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 3650 \
        -keyout ca.key -out ca.crt -subj "/CN=Nightflex Local Development CA" \
        -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
        -addext "keyUsage=critical,keyCertSign,cRLSign"
    openssl req -new -newkey rsa:3072 -nodes -keyout edge.key -out edge.csr \
        -subj "/CN=localhost"
    cat > edge.ext <<'EXTENSIONS'
subjectAltName=DNS:localhost,IP:127.0.0.1
basicConstraints=critical,CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
EXTENSIONS
    openssl x509 -req -in edge.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
        -out edge.crt -days 90 -sha256 -extfile edge.ext
    rm edge.csr edge.ext ca.srl
fi
check_certificates
chmod 600 ca.key
chmod 644 ca.crt edge.crt edge.key
CONTAINER

echo "Certificates ready. Trust ca.crt in your browser separately."
