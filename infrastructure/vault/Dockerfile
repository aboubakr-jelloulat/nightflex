FROM hashicorp/vault:2.2.0@sha256:e0acd3c681bdf57f002d7214e5d050b876e1704678005c6b0406dd96a65be919

# jq reads CLI JSON safely; Vault itself runs as the image's unprivileged user.
USER root
RUN apk add --no-cache jq \
    && mkdir -p /home/vault \
    && chown vault:vault /home/vault \
    && chmod 0700 /home/vault
# This is the Vault user's actual home; CLI tokens are never stored in its data volume.
ENV HOME=/home/vault
USER vault
         