# Fitting Room LAN Server

Fitting Room is a virtual try-on service for e-shops on a private network. It includes an admin console, a review queue, and a store portal. Next.js serves the console and proxies API requests to FastAPI. MySQL or MariaDB stores accounts, catalog data, and try-on history. Image files live on the LAN server.

For a native Fedora release, use the [Fedora build and startup guide](deploy/fedora/README.md).

## 1. Install the prerequisites

| Component | Version |
| --- | --- |
| Node.js and npm | Node.js **16.14.0–16.20.2**. The project uses Next.js 13.5.11. |
| Python | **3.10**, with `pip` and `venv` |
| Database | **MySQL 8.4** or **MariaDB 10.11** |
| Optional model | Git and Internet access for the initial FASHN package and checkpoint downloads |

On Windows, use the [Node.js 16.20.2 installer](https://nodejs.org/en/blog/release/v16.20.2) and install Python 3.10 with the Python Launcher. On Linux, use a Node.js 16 build for your architecture and a Python 3.10 installation that includes virtual environment support. Verify both runtimes in your terminal. [Python virtual environment documentation](https://docs.python.org/3.10/library/venv.html)

```powershell
# Windows PowerShell
node --version
npm.cmd --version
py -3.10 --version
```

```bash
# Linux
node --version
npm --version
python3.10 --version
```

Keep this installation on the private LAN. Node.js 16 and Next.js 13 are outside their standard support windows. [Node.js release status](https://nodejs.org/en/about/previous-releases) · [Next.js support policy](https://nextjs.org/support-policy)

## 2. Create the database and application user

Start the database before starting the app. On Windows with XAMPP, start **MySQL** in the XAMPP Control Panel. That label refers to the bundled MariaDB server. For a standalone Windows install, start the MySQL or MariaDB service in **Services**. On systemd-based Linux, use `sudo systemctl enable --now mysql` for MySQL or `sudo systemctl enable --now mariadb` for MariaDB. [XAMPP for Windows](https://www.apachefriends.org/faq_windows.html)

Open the database client as a database administrator. For a typical Windows XAMPP install, run the following in PowerShell.

```powershell
& 'C:\xampp\mysql\bin\mysql.exe' -u root -p
```

For a standalone installation, use `mysql -u root -p` from the installed MySQL client. On MariaDB installations that use local socket authentication for root, use `sudo mariadb` on Linux.

For a new installation, run the following SQL in the database client. Replace the password placeholder with a unique password and save it for the next step. Use the existing database and application credentials if you already set up this project.

```sql
CREATE DATABASE IF NOT EXISTS vton
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER 'vton'@'127.0.0.1'
  IDENTIFIED BY 'replace-with-a-unique-database-password';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
  ON vton.* TO 'vton'@'127.0.0.1';

EXIT;
```

The backend creates all application tables on its first launch and applies the archive column upgrade to an existing schema. The SQL above sets up the database and user. Table definitions live in [backend/app/models.py](backend/app/models.py) and startup setup lives in [backend/app/bootstrap.py](backend/app/bootstrap.py). [MySQL database creation](https://dev.mysql.com/doc/refman/8.4/en/create-database.html) · [MySQL account creation](https://dev.mysql.com/doc/refman/8.4/en/create-user.html)

## 3. Configure the root `.env`

From the project root, copy [`.env.example`](.env.example) for a new installation. If you already have `.env`, open it and keep the values for the existing database and images.

```powershell
# Windows PowerShell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```bash
# Linux
test -f .env || cp .env.example .env
```

Example for a Windows server on the LAN. Replace `192.168.1.50` with the server's own LAN address and use the database password from step 2. On Linux, use an absolute image directory such as `/srv/vton/images`. Give the account running Python write access to that folder or to its parent so Python can create it.

```dotenv
PUBLIC_ORIGIN=http://192.168.1.50:3000
VTON_HOST=0.0.0.0
VTON_PORT=3000
VTON_API_PORT=8000

MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=vton
MYSQL_USER=vton
MYSQL_PASSWORD=replace-with-a-unique-database-password

BOOTSTRAP_ADMIN_EMAIL=admin@example.lan
BOOTSTRAP_ADMIN_PASSWORD=

IMAGE_ROOT=D:/vton-data
INFERENCE_MODE=preview
```

| Setting | What to enter |
| --- | --- |
| `PUBLIC_ORIGIN` | The exact scheme, hostname or IP, and port used by browsers. For testing on the server alone, use `http://127.0.0.1:3000`. For LAN access, use the server's LAN IP or internal DNS name. Open that same address when signing in. |
| `VTON_HOST` and `VTON_PORT` | The Node listener. `0.0.0.0` accepts LAN connections and `127.0.0.1` restricts access to the server. The default port is `3000`. |
| `VTON_API_PORT` | The loopback port used by both launchers for FastAPI. The default is `8000`. |
| `MYSQL_*` | The host, port, database, user, and password from step 2. An optional `DATABASE_URL` overrides all five values. |
| `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` | The first admin's email and password. Leave the password blank to enter it at the terminal on first launch. Use at least 12 characters. An existing admin keeps their credentials. |
| `IMAGE_ROOT` | The folder for product, person, and result images. A relative path resolves from the backend's working directory. |
| `INFERENCE_MODE` | Use `preview` to verify the workflow with a labeled side-by-side image. Use `command` for a configured inference program or `disabled` to run without image generation. |

Both launchers read the root `.env` and give pre-existing environment variables precedence. Keep this file private. Restart the applicable launcher after changing settings.

## 4. Create the backend virtual environment and start FastAPI

Run one of these blocks from the project root. The first launch may prompt for the initial admin password. Leave this terminal running.

**Windows PowerShell**

```powershell
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install -r requirements.txt
python index.py
```

If PowerShell blocks activation, run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe index.py` directly from `backend`.

**Linux**

```bash
cd backend
python3.10 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install -r requirements.txt
python index.py
```

FastAPI listens on `127.0.0.1:8000` with the defaults. To change this port, set `VTON_API_PORT` in the root `.env` and restart both launchers. Running `python index.py --port 8001` overrides the backend port for that process. Node still uses the port from its own environment or `.env`.

## 5. Build and start Next.js

Open a second terminal at the project root. Install from the lockfile, build, and leave the frontend running.

**Windows PowerShell**

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
npm.cmd start
```

In Windows Command Prompt or on Linux, use `npm` in place of `npm.cmd`.

**Linux**

```bash
cd frontend
npm ci
npm run build
npm start
```

On later starts, start the database first, run `python index.py` from the backend virtual environment, and run `npm start` from `frontend`. Rebuild when frontend source or dependencies change. To stop the services, wait for active try-ons to finish and press **Ctrl+C** in the frontend and backend terminals.

## 6. Verify the LAN setup

1. On the server, open `http://127.0.0.1:3000/api/health` with the default HTTP port. A healthy frontend, API, and database return `{"status":"ok"}`.
2. On a LAN device, open your configured `PUBLIC_ORIGIN`, such as `http://192.168.1.50:3000`. Sign in with the admin account from step 3.
3. If LAN clients cannot connect, allow inbound TCP traffic on the frontend port from your private subnet in the server firewall. Keep FastAPI and a database installed on this same server bound to loopback. Find the server's LAN address with `ipconfig` on Windows or `ip -br address` on Linux.

For HTTPS, set `VTON_TLS_CERT` and `VTON_TLS_KEY` to the PEM files readable by Node, set `PUBLIC_ORIGIN` to the matching `https://` address, and restart both launchers. Use a certificate trusted by LAN devices that matches the hostname or IP in that URL. Node serves HTTPS directly. Use the HTTPS URL for health checks once configured.

## 7. Test with the browser upload page

1. Start with `INFERENCE_MODE=preview` so the test can run without model downloads.
2. Open `/api/try-on-test.html` on `PUBLIC_ORIGIN` and sign in as an administrator.
3. Under **Test store and key**, enter the site name, site URL, optional contact number, allowed IP, and paid period in months. Use the **source IP shown on the page** for this browser test. Start the period today or use an existing covered period. Click **Create store and key**, or paste an existing key whose IP and dates cover the test.
4. Select the garment category and photo type, upload a garment and a person image, and click **Generate try-on**. Preview mode shows both inputs side-by-side. A configured model shows the generated result.
5. Open **History** to check the inputs and result. The page creates real store, product, and try-on records in this installation. The test garment is published automatically.

## Optional FASHN VTON v1.5 evaluation

The bundled FASHN adapter is for research and evaluation. Its human parser inherits the NVIDIA SegFormer license, which restricts use to non-commercial research or evaluation. Use an inference stack licensed for your paid e-shop service. [FASHN Human Parser license](https://github.com/fashn-AI/fashn-human-parser/blob/main/LICENSE) · [NVIDIA SegFormer license](https://github.com/NVlabs/SegFormer/blob/master/LICENSE)

Create a separate Python 3.10 environment for the model. For the following examples, run from the project root. The FASHN source and weights will live under `.runtime`.

```powershell
# Windows PowerShell
New-Item -ItemType Directory -Force .runtime | Out-Null
git clone https://github.com/fashn-AI/fashn-vton-1.5.git .runtime/fashn-vton-1.5
py -3.10 -m venv .runtime/fashn-venv
.\.runtime\fashn-venv\Scripts\Activate.ps1
cd .runtime/fashn-vton-1.5
$env:HF_HOME = (Join-Path (Resolve-Path ..).Path 'fashn-hf-cache')
```

```bash
# Linux
mkdir -p .runtime
git clone https://github.com/fashn-AI/fashn-vton-1.5.git .runtime/fashn-vton-1.5
python3.10 -m venv .runtime/fashn-venv
source .runtime/fashn-venv/bin/activate
cd .runtime/fashn-vton-1.5
export HF_HOME="$(cd .. && pwd)/fashn-hf-cache"
```

Choose the PyTorch install for your system. These examples use the 2.9.1 wheels for Windows and Linux. For a compatible NVIDIA GPU, check the driver with `nvidia-smi` and choose a CUDA wheel supported by the GPU and driver. [PyTorch wheel commands](https://pytorch.org/get-started/previous-versions/#v291) · [NVIDIA driver compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)

```text
# CPU
python -m pip install torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cpu

# OR NVIDIA CUDA 12.8
python -m pip install torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128
```

From the FASHN source directory, install the model package. Use the CPU ONNX Runtime substitution on a CPU-only installation. [FASHN installation guide](https://github.com/fashn-AI/fashn-vton-1.5#local-installation)

**CPU**

```text
python -m pip install -e . onnxruntime-gpu==1.23.2
python -m pip uninstall -y onnxruntime-gpu
python -m pip install onnxruntime==1.23.2
```

**NVIDIA CUDA 12.8**

```text
python -m pip install -e . onnxruntime-gpu==1.23.2
```

This ONNX Runtime version uses CUDA 12.8 and cuDNN 9. Keep it paired with the CUDA 12.8 PyTorch wheel above. [ONNX Runtime CUDA compatibility](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html#cuda-12x)

With Internet access, download the model and pose checkpoints and populate the human parser cache. Allow several gigabytes for packages and weights. Keep the weights folder and `HF_HOME` cache for offline use. [Upstream weight download script](https://github.com/fashn-AI/fashn-vton-1.5/blob/main/scripts/download_weights.py)

```text
python scripts/download_weights.py --weights-dir ../fashn-weights
python -c "import torch; print(torch.__version__); print('CUDA available:', torch.cuda.is_available())"
```

For GPU use, verify that the check prints `CUDA available: True`. If it prints `False`, check the driver, GPU support, installed wheel, and the interpreter selected by the inference command. The adapter automatically uses CPU when PyTorch reports CUDA unavailable. CPU generation can take many minutes. [FASHN usage notes](https://github.com/fashn-AI/fashn-vton-1.5#usage)

Add the following to the **project root** `.env` after replacing the Windows paths with your own. Use forward slashes in Windows JSON paths.

```dotenv
INFERENCE_MODE=command
INFERENCE_VERSION=fashn-vton-1.5-evaluation
INFERENCE_TIMEOUT=1800
FASHN_EVALUATION_ONLY=1
FASHN_NUM_TIMESTEPS=20
FASHN_WEIGHTS_DIR=D:/Projects/vton-server/.runtime/fashn-weights
HF_HOME=D:/Projects/vton-server/.runtime/fashn-hf-cache
HF_HUB_OFFLINE=1
INFERENCE_COMMAND=["D:/Projects/vton-server/.runtime/fashn-venv/Scripts/python.exe","D:/Projects/vton-server/backend/app/fashn_evaluation.py"]
```

For a Linux checkout at `/opt/vton-server`, use `/opt/vton-server/.runtime/fashn-weights` and `/opt/vton-server/.runtime/fashn-hf-cache` for the two directories. Set the command to the Linux virtual environment and adapter paths.

```dotenv
INFERENCE_COMMAND=["/opt/vton-server/.runtime/fashn-venv/bin/python","/opt/vton-server/backend/app/fashn_evaluation.py"]
```

Start the backend again from its own `backend/.venv`. It launches the model using the separate Python executable in `INFERENCE_COMMAND`. Rerun the browser test to confirm the actual model loads. If weights are missing, populate the cache online before enabling `HF_HUB_OFFLINE=1`. The example sets a 30-minute timeout per attempt and 20 diffusion timesteps. Adjust these values for your hardware.

Other inference programs can use `INFERENCE_MODE=command`. The worker appends `--person`, `--garment`, `--category`, `--photo-type`, and `--output` to the JSON command array. The program saves the output image at the supplied path and exits successfully.

## Admin, reviewer, and store workflow

| Page | Tasks |
| --- | --- |
| **Dashboard** `/admin/dashboard` | See store and product counts, active products per store, distinct shoppers per store, and paid access expiring within three days. |
| **Stores** `/admin/stores` | Create or edit stores. In **Manage → Access & keys**, add a paid period and click **Generate key**. Copy the key when it appears and give it to the e-shop backend. Use **Staff** for store portal accounts and **Reviewer accounts** for reviewers. |
| **Products** `/admin/products` | Search and filter by store, status, and category. Activate or deactivate individual or selected products. Import up to 100 CSV rows at a time using the template and the named image files, or export the filtered list. |
| **Review queue** `/review` | Publish pending submissions or reject them with a note. |
| **History** `/admin/history` | Filter saved try-ons by store, date, and status. Open the person image, garment image, result, and shopper information. |
| **Store portal** `/store/products` and `/store/history` | Store staff sign in on the same LAN address to submit and check products and view their own store's try-on history. |

Set each store's allowed IP to the e-shop backend's source IP or a CIDR range. Paid periods start and end at midnight UTC, with an exclusive end date. Renew using a consecutive period. To rotate a key, issue and deploy a new one, then revoke the previous one.

To remove a store from the current list and suspend its API and portal access, use **Stores → Manage → Archive store → Confirm archive**. Admins keep access to its saved try-ons in **History**. **Stores → Archived → Manage → Restore store** brings back the store with its existing products and access settings.

## E-shop API

Send the request from the e-shop backend using `Authorization: Bearer <key>`. The store must be enabled, have coverage for the current time, and allow the sender's IP. The OpenAPI schema is at `/api/openapi.json` under `PUBLIC_ORIGIN`.

| Request | Fields and result |
| --- | --- |
| `POST /api/v1/products` | Multipart fields `external_id` (the store's own product ID), `name`, `category` (`tops`, `bottoms`, `one-pieces`), `photo_type` (`flat-lay`, `model`), and `image`. Returns a pending submission. |
| `GET /api/v1/products/{external_id}` | Returns review status, active status, and any rejection note. |
| `POST /api/v1/try-ons` | Multipart fields `product_id` (the external product ID), `shopper_id`, `photo`, and optional `shopper_info` JSON with `display_name` or `reference`. The product must be published and active. Returns HTTP 202 and a status URL in the `Location` header. |
| `GET /api/v1/try-ons/{id}` | Poll this endpoint for `queued`, `processing`, `succeeded`, or `failed`. The successful response includes `result_url`. |
| `GET /api/v1/try-ons/{id}/result` | Downloads the JPEG with the same store key. The e-shop backend can then serve the result to its customer. |

For try-on retries, reuse an `Idempotency-Key` header with the same product, shopper fields, and uploaded image bytes.

## Images and backups

Files are organized by type and UTC write month under `IMAGE_ROOT`, for example:

```text
products/2026/12/<image-id>.jpg
shoppers/2026/12/<image-id>.jpg
results/2026/12/<image-id>.jpg
```

Uploads accept still JPEG, PNG, and WebP images up to 8 MB and 20 megapixels per image. The app normalizes uploads to JPEG. Saved try-ons reference the exact garment version used. History and the image files are retained by default. If a file is removed manually, its history metadata stays in MySQL and its download becomes unavailable.

For a consistent backup, wait for active jobs to finish and stop both app launchers. Export the database with `mysqldump` or `mariadb-dump` while the database server is running, then copy the whole `IMAGE_ROOT` directory before restarting the app. Restore the database and images from the same backup. Store `.env` securely with the configuration backup.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| MySQL connection refused, including Windows error 10061 | Start MySQL or MariaDB. Check `MYSQL_HOST` and `MYSQL_PORT`. In XAMPP, confirm **MySQL** is running and shows the same port. |
| MySQL access denied or unknown database | Check the root `.env` and the account's grants. Test the same host, TCP port, user, and database in the database client. Check whether `DATABASE_URL` overrides them. |
| `ModuleNotFoundError` during startup | Activate `backend/.venv`, check that `python --version` shows Python 3.10, and install `backend/requirements.txt` with that interpreter. |
| Next.js reports a missing production build | From `frontend`, run `npm ci` and `npm run build` under Node.js 16, then start with `npm start`. |
| HTTP 502 from `/api/health` | Check the Python terminal for startup errors and verify that both launchers use the same `VTON_API_PORT`. |
| Sign-in returns “Open the console using its configured URL” | Use the exact `PUBLIC_ORIGIN` in the browser, including its scheme and port. Restart both launchers after changing it. |
| API returns 401 or 403 | For 401, check the bearer key and revocation status. For 403, check the store is current and enabled, the paid period is active, and the actual source IP is allowed. |
| Store is missing from the current list | Open **Stores → Archived** and restore it if needed. |
| Try-on is disabled, stalled, or failed | Check `INFERENCE_MODE`, the backend logs, and **History**. For command mode, verify the inference Python path, weights, cache, and timeout. Run the inference program directly with sample input to see its own errors. |
| Images cannot be saved | Check write permission and free disk space for `IMAGE_ROOT`. |

## Development checks

From `frontend`, use Node.js 16 to run `npm ci`, `npm run typecheck`, and `npm run build`. For local Next.js development, export `LOCAL_API_URL=http://127.0.0.1:8000` before `npm run dev` and configure FastAPI's `PUBLIC_ORIGIN=http://localhost:3000` to match the browser URL.

From the backend virtual environment, run `python -m pip install -r requirements-dev.txt` and `python -m unittest discover -s tests -v`. The tests default to a disposable SQLite database and image directory. To test MySQL, set `VTON_TEST_DATABASE_URL` to a separate empty test database. The test suite writes accounts and try-on records there.
