#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != Linux ]]; then
  printf 'Run this build script on Fedora Linux.\n' >&2
  exit 1
fi

# SHA-256 digests from the signed Node.js 16.20.2 release checksums.
case "$(uname -m)" in
  x86_64)
    node_arch=x64
    node_sha256=874463523f26ed528634580247f403d200ba17a31adf2de98a7b124c6eb33d87
    ;;
  aarch64)
    node_arch=arm64
    node_sha256=e88d86154d1ce53dc52fd74d79d4bfdf0b05f58c0bb2639adfa36e9378b770c4
    ;;
  *)
    printf 'This Fedora build supports x86_64 and aarch64.\n' >&2
    exit 1
    ;;
esac

for command in uv curl tar xz sha256sum flock; do
  if ! command -v "$command" >/dev/null; then
    printf 'Missing %s. Install the Fedora prerequisites in deploy/fedora/README.md.\n' "$command" >&2
    exit 1
  fi
done

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
runtime_dir="$project_dir/.runtime/fedora"
node_dir="$runtime_dir/node"
python="$project_dir/backend/.venv/bin/python"
node_version=16.20.2
python_version=3.10.22

mkdir -p -- "$runtime_dir"
exec 9>"$runtime_dir/build.lock"
if ! flock -n 9; then
  printf 'A Fedora build is already running in this checkout.\n' >&2
  exit 1
fi

if [[ ! -e "$node_dir" ]]; then
  (
    staging_dir="$(mktemp -d "$runtime_dir/node-download.XXXXXXXX")"
    trap 'rm -rf -- "$staging_dir"' EXIT
    download_name="node-v$node_version-linux-$node_arch"
    archive="$staging_dir/$download_name.tar.xz"
    curl --fail --location --silent --show-error --retry 2 --proto '=https' --proto-redir '=https' \
      --output "$archive" "https://nodejs.org/dist/v$node_version/$download_name.tar.xz"
    if ! printf '%s  %s\n' "$node_sha256" "$archive" | sha256sum --check --status; then
      printf 'The Node.js download failed its SHA-256 check.\n' >&2
      exit 1
    fi
    tar -xJf "$archive" -C "$staging_dir"
    mv -T -- "$staging_dir/$download_name" "$node_dir"
  )
fi

export PATH="$node_dir/bin:$PATH"
if [[ ! -x "$node_dir/bin/node" || "$("$node_dir/bin/node" --version)" != "v$node_version" ]]; then
  printf 'Expected Node.js %s in %s. Move that directory aside and retry the build.\n' "$node_version" "$node_dir" >&2
  exit 1
fi

export UV_PYTHON_INSTALL_DIR="$runtime_dir/python"
uv python install --no-bin "$python_version"
if [[ ! -e "$project_dir/backend/.venv" ]]; then
  uv venv --managed-python --python "$python_version" --seed "$project_dir/backend/.venv"
fi
if [[ ! -x "$python" ]] || ! "$python" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 10))'; then
  printf 'Expected a Linux Python 3.10 environment in backend/.venv. Move it aside and retry the build.\n' >&2
  exit 1
fi
"$python" -m pip install -r "$project_dir/backend/requirements.txt"

cd -- "$project_dir/frontend"
npm ci
npm run build

printf '\nFedora build complete. Follow deploy/fedora/README.md to configure and start the app.\n'
