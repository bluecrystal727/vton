# Fedora build and startup

Use this release on an x86-64 or ARM64 Fedora Workstation or Server. The build installs Node.js 16.20.2 and creates a Python 3.10.22 virtual environment in the checkout. It downloads build dependencies on the first run. Both app services run directly on the Fedora host.

## Install the prerequisites and build

Extract `vton-server-fedora.tar.gz` into a new directory, then run the following from the extracted `vton-server` directory. Run the build as the account that will run the app.

```bash
sudo dnf install curl tar xz coreutils util-linux uv mariadb10.11-server
bash deploy/fedora/build.sh
```

The build verifies Node.js against the official release checksum, installs backend dependencies into `backend/.venv`, and builds the frontend into `frontend/.next`. Stop both app processes before rebuilding an existing installation. [Node.js 16.20.2 release](https://nodejs.org/en/blog/release/v16.20.2) · [Fedora uv package](https://packages.fedoraproject.org/pkgs/uv/uv/) · [Fedora MariaDB 10.11 package](https://packages.fedoraproject.org/pkgs/mariadb10.11/mariadb10.11-server/)

## Configure the database and LAN address

```bash
sudo systemctl enable --now mariadb
sudo mariadb
```

Run the SQL in [Create the database and application user](../../README.md#2-create-the-database-and-application-user). For a Windows migration, restore your database dump and copy the matching `IMAGE_ROOT` folder before starting the app. This preserves store, product, and history records with their images.

From the project root, create the settings file if needed.

```bash
test -f .env || cp .env.example .env
```

Edit `.env` in the project root. Set `MYSQL_PASSWORD` to the application user's database password. Set `PUBLIC_ORIGIN` to the address clients will actually open, such as `http://192.168.1.50:3000`. `VTON_HOST=0.0.0.0` lets Node accept LAN connections. With `IMAGE_ROOT=./data`, the backend writes images to `backend/data`. Set `INFERENCE_MODE=preview` for the first browser test. Allow TCP port 3000 from the LAN subnet in Fedora's firewall. FastAPI uses loopback port 8000.

## Start the services

**Terminal 1**, from the project root

```bash
cd backend
source .venv/bin/activate
python index.py
```

The backend sets up the tables and prompts for the initial admin password on a fresh database when `BOOTSTRAP_ADMIN_PASSWORD` is blank.

**Terminal 2**, from the project root

```bash
export PATH="$PWD/.runtime/fedora/node/bin:$PATH"
cd frontend
npm start
```

Open the configured LAN address. `/api/health` should return `{"status":"ok"}`. Sign in to the console or open `/api/try-on-test.html` to upload a garment and a person image.

For real FASHN evaluation, follow the [FASHN setup](../../README.md#optional-fashn-vton-v15-evaluation) and use Linux paths for the separate model environment, checkpoints, and offline cache.
