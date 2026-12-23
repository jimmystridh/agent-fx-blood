FROM debian:trixie-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
      clang-19 lld-19 libc6-dev libc6-dev-amd64-cross libgcc-14-dev-amd64-cross git curl python3 ca-certificates procps caddy >/dev/null \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld
WORKDIR /tmp/blood
RUN set -eu; arch=$(uname -m | sed 's/aarch64/arm64/'); file=blood-0.0.19-linux-$arch.tar.gz; \
    base=https://github.com/anomalyco/blood/releases/download/v0.0.19; \
    curl -fsSLO $base/$file; curl -fsSLO $base/SHA256SUMS.txt; \
    grep " $file\$" SHA256SUMS.txt | sha256sum -c -; mkdir /opt/blood; tar -xzf $file -C /opt/blood; rm $file
ENV PATH=/opt/blood:$PATH BLOOD_CC=/usr/bin/clang-19
WORKDIR /work
RUN blood --version
