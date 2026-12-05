# Docker deployment

The VPS runs both services from the repository root. Docker is not required for local development.

## VPS checks

Run these commands from `/home/dpc/apps/sandauthaubot/app`:

```bash
docker --version
docker compose version
docker info --format '{{.ServerVersion}}'
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}\t{{.Status}}'
```

The commands are read-only. Do not run `docker compose down` because the VPS hosts other projects.

## Certificates

Create certificates on the VPS before starting the stack. The certificate must include the Docker service name `elasticsearch`.

```bash
mkdir -p deploy/certs
openssl req -x509 -nodes -newkey rsa:2048 \
  -keyout deploy/certs/http.key \
  -out deploy/certs/http.crt \
  -days 825 \
  -subj '/CN=elasticsearch' \
  -addext 'subjectAltName=DNS:elasticsearch,DNS:localhost,IP:127.0.0.1'
cp deploy/certs/http.crt deploy/certs/ca.crt
sudo chown 1000:0 deploy/certs/http.key deploy/certs/http.crt deploy/certs/ca.crt
chmod 640 deploy/certs/http.key
chmod 644 deploy/certs/http.crt deploy/certs/ca.crt
```

The certificate files are ignored by Git and remain on the VPS.

Snapshot files are uploaded to `./snapshots` on the VPS and mounted into Elasticsearch. Elasticsearch needs write access to create repository verification files.

The index also requires `deploy/es-config/synonyms.txt`. Copy the matching file from the local Elasticsearch installation to this VPS path before restoring the snapshot.

## Runtime environment

Create `backend/.env` on the VPS and set at least `ES_PASSWORD`, `DEEPSEEK_API_KEY`, `ES_INDEX`, `MODEL_NAME`, and `EMBEDDING_DIM`. Use `chmod 600 backend/.env`.

The compose command must load the same file for `${ES_PASSWORD}` interpolation:

```bash
docker compose --env-file backend/.env config
docker compose --env-file backend/.env up -d --build
```
