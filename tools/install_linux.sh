#!/bin/sh
# Puts the pinned Blood and Caddy into FOLDER, and installs Clang 19. For Debian and Ubuntu.
#   tools/install_linux.sh FOLDER
set -eu
folder=$1 blood=0.0.19 caddy=2.11.9
mkdir -p "$folder"
cd "$folder"
root=$([ "$(id -u)" = 0 ] || echo sudo)
$root apt-get update -qq
$root apt-get install -y -qq --no-install-recommends clang-19 lld-19 libc6-dev curl ca-certificates git >/dev/null
$root ln -sf /usr/bin/clang-19 /usr/local/bin/clang
$root ln -sf /usr/bin/ld.lld-19 /usr/local/bin/ld.lld

case $(uname -m) in x86_64) blood_arch=x86_64 caddy_arch=amd64 ;; aarch64) blood_arch=arm64 caddy_arch=arm64 ;; esac
fetch() { # RELEASE_ADDRESS ARCHIVE CHECKSUMS CHECKER
  curl -fsSLO "$1/$2"
  curl -fsSL "$1/$3" | grep " $2\$" > wanted
  "$4" -c wanted
  tar -xzf "$2"
  rm "$2" wanted
}
fetch https://github.com/anomalyco/blood/releases/download/v$blood blood-$blood-linux-$blood_arch.tar.gz SHA256SUMS.txt sha256sum
fetch https://github.com/caddyserver/caddy/releases/download/v$caddy caddy_${caddy}_linux_$caddy_arch.tar.gz caddy_${caddy}_checksums.txt sha512sum
