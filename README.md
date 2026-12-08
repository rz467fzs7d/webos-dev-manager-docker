# webos-dev-manager-docker

Docker/noVNC packaging for the unmodified webOSbrew Dev Manager desktop release.

Build on an amd64 Docker host:

```sh
docker build --build-arg DEVMAN_VERSION=1.99.21 -t webos-dev-manager-docker:1.99.21 .
```

Published image: `ghcr.io/rz467fzs7d/webos-dev-manager-docker:1.99.21`. GitHub Actions builds the image, checks the application window and noVNC endpoint, then publishes that tested image. Ubuntu 24.04 provides WebKitGTK/GTK dependencies. Xvfb, Fluxbox, x11vnc and noVNC provide the browser-accessible desktop. The app runs unprivileged as UID 1000. VNC binds only loopback inside the container; only noVNC port 6080 is published.

Set `VNC_PASSWORD` (traditional VNC uses 8 characters), optionally `DESKTOP_SIZE`, and mount persistent `/home/devman`. noVNC URL: `/vnc.html?autoconnect=true&resize=scale`.

No upstream application source changes. Downloads originate from https://github.com/webosbrew/dev-manager-desktop/releases. Upstream Dev Manager is Apache-2.0; dependencies retain their respective licenses. This is community packaging, not an LG official image.

Verified release download SHA-256 (`webos-dev-manager_1.99.21_amd64.deb`): `9ecbe5052281ec5c1544ec19f202e9d5f30e5a1bebc35b80354031d2abb98c35`.

Deployment registry: `registry.cn-hangzhou.aliyuncs.com/pgu/webos-dev-manager-docker`. Configure repository secrets `ALIYUN_USERNAME` and `ALIYUN_PASSWORD` for CI publishing; runtime authentication stays on the deployment host. Both registries receive the same tested image.
