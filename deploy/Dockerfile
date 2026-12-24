# Builds an app and the server's tests for Cloud Run (linux/amd64) on either kind of Linux machine.
#   docker build --platform linux/amd64 --provenance=false -f deploy/Dockerfile --target server --build-arg APP=assistant .
FROM --platform=$BUILDPLATFORM debian:trixie-slim AS tools
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
      clang-19 lld-19 libc6-dev libc6-dev-amd64-cross libgcc-14-dev-amd64-cross git curl ca-certificates >/dev/null \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld
WORKDIR /tmp/blood
RUN set -eu; arch=$(uname -m | sed 's/aarch64/arm64/'); file=blood-0.0.19-linux-$arch.tar.gz; \
    base=https://github.com/anomalyco/blood/releases/download/v0.0.19; \
    curl -fsSLO $base/$file; curl -fsSLO $base/SHA256SUMS.txt; \
    grep " $file\$" SHA256SUMS.txt | sha256sum -c -; mkdir /opt/blood; tar -xzf $file -C /opt/blood; rm $file
ENV PATH=/opt/blood:$PATH BLOOD_CC=/usr/bin/clang-19 BLOOD_CPU=generic
WORKDIR /work

FROM tools AS build
ARG APP=assistant
COPY workspace.blood package.lock ./
COPY pkg pkg
COPY apps apps
RUN blood pkg fetch && blood build $APP.main --target x86_64-linux-gnu -o /out/server

FROM debian:trixie-slim AS server
COPY --from=build /out/server /usr/local/bin/server
COPY apps/assistant/agents /srv/agents
COPY apps/assistant/skills /srv/skills
COPY apps/assistant/workflows /srv/workflows
# Without these, the C library keeps the memory of every file that was sent, and a few rounds of big
# ones end the server.
ENV MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=262144 MALLOC_TRIM_THRESHOLD_=262144
USER nobody
CMD ["server"]
