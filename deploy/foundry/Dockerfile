# The hosted agent of apps/hosted, or of another app with `--build-arg APP=NAME`, for Microsoft Foundry.
#   docker build --platform linux/amd64 --provenance=false -f deploy/foundry/Dockerfile -t hosted-agent .
FROM --platform=$BUILDPLATFORM debian:trixie-slim AS build
ARG APP=hosted
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
      clang-19 lld-19 libc6-dev libc6-dev-amd64-cross libgcc-14-dev-amd64-cross git curl ca-certificates >/dev/null \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld
WORKDIR /tmp/blood
RUN set -eu; arch=$(uname -m | sed 's/aarch64/arm64/'); file=blood-0.0.23-linux-$arch.tar.gz; \
    base=https://github.com/anomalyco/blood/releases/download/v0.0.23; \
    curl -fsSLO $base/$file; curl -fsSLO $base/SHA256SUMS.txt; \
    grep " $file\$" SHA256SUMS.txt | sha256sum -c -; mkdir /opt/blood; tar -xzf $file -C /opt/blood; rm $file
ENV PATH=/opt/blood:$PATH BLOOD_CC=/usr/bin/clang-19 BLOOD_CPU=generic
WORKDIR /work
COPY workspace.blood package.lock ./
COPY pkg pkg
COPY apps apps
RUN blood pkg fetch && blood build $APP.main --target x86_64-linux-gnu -o /out/server

FROM caddy:2.11.9-alpine AS proxy

FROM debian:trixie-slim
COPY --from=proxy /usr/bin/caddy /usr/local/bin/caddy
COPY --from=proxy /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build /out/server /usr/local/bin/server
COPY deploy/foundry/Caddyfile /etc/caddy/Caddyfile
COPY deploy/foundry/start.sh /usr/local/bin/start
ENV MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=262144 MALLOC_TRIM_THRESHOLD_=262144 LOG_FORMAT=json
EXPOSE 8088
CMD ["start"]
