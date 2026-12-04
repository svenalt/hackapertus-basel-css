#!/bin/sh
# Run by the nginx image at container start (/docker-entrypoint.d/). Creates a
# self-signed certificate for the HTTPS port unless one is already there, for example
# mounted at /etc/nginx/certs (cert.pem, key.pem). Browsers warn once about it; HTTPS
# makes the page a secure context, so the microphone works from other devices too.
set -eu

CERT_DIR=/etc/nginx/certs
if [ -f "$CERT_DIR/cert.pem" ] && [ -f "$CERT_DIR/key.pem" ]; then
    echo "$0: using the certificate in $CERT_DIR"
    exit 0
fi

mkdir -p "$CERT_DIR"
openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
    -subj "/CN=voicebot" -addext "subjectAltName=DNS:localhost" \
    -keyout "$CERT_DIR/key.pem" -out "$CERT_DIR/cert.pem" 2>/dev/null
echo "$0: created a self-signed certificate in $CERT_DIR"
