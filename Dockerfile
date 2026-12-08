FROM ubuntu:24.04
ARG DEVMAN_VERSION=1.99.21
ARG DEVMAN_SHA256=9ecbe5052281ec5c1544ec19f202e9d5f30e5a1bebc35b80354031d2abb98c35
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xvfb x11vnc novnc websockify fluxbox dbus-x11 x11-utils tini fonts-noto-cjk openssh-client jq \
    && curl -fL --retry 3 "https://github.com/webosbrew/dev-manager-desktop/releases/download/v${DEVMAN_VERSION}/webos-dev-manager_${DEVMAN_VERSION}_amd64.deb" -o /tmp/devman.deb \
    && echo "${DEVMAN_SHA256}  /tmp/devman.deb" | sha256sum -c - \
    && apt-get install -y --no-install-recommends /tmp/devman.deb \
    && rm -f /tmp/devman.deb && rm -rf /var/lib/apt/lists/* \
    && if id ubuntu >/dev/null 2>&1; then userdel ubuntu; fi \
    && useradd -m -u 1000 -s /bin/bash devman
ENV HOME=/home/devman DISPLAY=:0 XDG_RUNTIME_DIR=/tmp/devman-runtime \
    LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 \
    WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1
COPY entrypoint.sh /usr/local/bin/desktop-entrypoint
RUN chmod 755 /usr/local/bin/desktop-entrypoint
USER devman
WORKDIR /home/devman
EXPOSE 6080
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/desktop-entrypoint"]
