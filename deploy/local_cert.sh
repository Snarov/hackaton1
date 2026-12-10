#!/usr/bin/env bash
# Сертификат для локальной обкатки: свой удостоверяющий центр и сертификат на BASE и *.BASE.
#   ./local_cert.sh miniweb.localhost
# Клиентам — доверять certs/ca.pem: curl --cacert certs/ca.pem …, в Python — SSL_CERT_FILE=certs/ca.pem.
# На сервере вместо этого — настоящий wildcard-сертификат (README.md, раздел «Сертификат»).
set -euo pipefail
BASE=${1:?домен, например miniweb.localhost}
cd "$(dirname "$0")/certs"
openssl ecparam -name prime256v1 -genkey -noout -out ca.key
# Python 3.13 проверяет строго: у центра должны быть basicConstraints и keyUsage
openssl req -x509 -new -key ca.key -sha256 -days 365 -subj "/CN=miniweb local CA" -out ca.pem \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -addext "subjectKeyIdentifier=hash"
openssl ecparam -name prime256v1 -genkey -noout -out privkey.pem
openssl req -new -key privkey.pem -subj "/CN=$BASE" -out site.csr
printf 'subjectAltName=DNS:%s,DNS:*.%s\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\n' \
  "$BASE" "$BASE" > site.ext
openssl x509 -req -in site.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 365 -sha256 -extfile site.ext -out site.pem
cat site.pem ca.pem > fullchain.pem
rm -f site.csr site.ext ca.srl
chmod 644 privkey.pem
echo "готово: certs/fullchain.pem, certs/privkey.pem; доверять certs/ca.pem"
