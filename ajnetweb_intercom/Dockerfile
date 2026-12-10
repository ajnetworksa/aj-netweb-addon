ARG BUILD_FROM
FROM $BUILD_FROM

ARG BUILD_ARCH
# go2rtc for live view + talk-back (Home Assistant's built-in one has no API for add-ons any more).
# Pinned release, checked against its SHA-256 (>= 1.9.14 has the 2026 security fix).
ARG GO2RTC_VERSION=1.9.15
RUN set -e; \
    case "${BUILD_ARCH}" in \
      aarch64) GA=arm64; SUM=af416f22b21a24ab83b8d78642190b4932ae695b4e386853f11d1b0319781763 ;; \
      amd64)   GA=amd64; SUM=20b46c6910734cb05ecefb234066f36868ff19b42ba1418a7a32e13a3e035712 ;; \
      *) echo "unsupported arch ${BUILD_ARCH}"; exit 1 ;; \
    esac; \
    wget -q -O /usr/local/bin/go2rtc "https://github.com/AlexxIT/go2rtc/releases/download/v${GO2RTC_VERSION}/go2rtc_linux_${GA}"; \
    echo "${SUM}  /usr/local/bin/go2rtc" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/go2rtc

# Install Python 3, requests, websocket client, and curl
RUN apk add --no-cache \
    python3 \
    py3-pip \
    py3-requests \
    py3-cryptography \
    py3-websocket-client \
    curl

WORKDIR /app

COPY run.sh /run.sh
COPY *.py /app/
COPY www /app/www

RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
