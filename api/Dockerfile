FROM rust:1.92-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends libssh-dev pkg-config
RUN git clone https://github.com/webosbrew/ares-cli-rs /src && git -C /src checkout 1134f40c292cf1edc0079fb7e01a6453e6b71d17
WORKDIR /src
COPY webos-pair-key.rs /src/ares-novacom/src/bin/webos-pair-key.rs
RUN cargo build --locked --release -p ares-install -p ares-launch -p ares-shell -p ares-novacom --bins
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates libssh-4 && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 -d /home/devman webos
COPY --from=build /src/target/release/ares-install /src/target/release/ares-launch /src/target/release/ares-shell /src/target/release/webos-pair-key /usr/local/bin/
COPY server.py /opt/server.py
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/home/devman
USER 1000:1000
EXPOSE 8080
ENTRYPOINT ["python3", "/opt/server.py"]
