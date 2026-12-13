# Deploying Crystal

Crystal lives in `/var/www/crystal`. Eatro (`/var/www/tresto`) runs its own nginx container, `tresto-nginx-1`, which owns ports 80 and 443. That container also serves `crystalstoreiq.com`, using a separate site file. Eatro's `docker-compose.yml` and nginx template are not edited. One added file, `/var/www/tresto/docker-compose.override.yml`, mounts crystal's site file and joins the shared `crystal_edge` network.

Crystal keeps its own containers, database, certificate and logs. If crystal is stopped, eatro keeps working.

## One-time setup (as root)

```sh
# 1. Crystal containers on the shared network
cd /var/www/crystal && git pull
docker network create crystal_edge
docker compose up -d --remove-orphans

# 2. Starter site file (HTTP only, for the certificate) + eatro override
mkdir -p /etc/nginx-crystal /var/www/certbot
cp deploy/nginx/crystal-bootstrap.conf /etc/nginx-crystal/crystal.conf
cp deploy/tresto/docker-compose.override.yml /var/www/tresto/

# 3. Recreate eatro's nginx only (a few seconds' blip), then check eatro.org
cd /var/www/tresto
docker compose config | grep -n crystal      # expect the 2 mounts + crystal_edge
docker compose up -d --no-deps nginx

# 4. Certificate (renewals reload nginx automatically)
certbot certonly --webroot -w /var/www/certbot \
  -d crystalstoreiq.com -d www.crystalstoreiq.com \
  --deploy-hook "docker exec tresto-nginx-1 nginx -s reload"

# 5. Switch to the full HTTPS site file
sh /var/www/crystal/deploy/deploy.sh
```

Then set `SECURE_COOKIES=true` in `/var/www/crystal/.env` and run `docker compose up -d` in `/var/www/crystal`.

## Every update

```sh
sh /var/www/crystal/deploy/deploy.sh
```

If eatro's own deploy runs `docker compose -f docker-compose.yml ...`, the override is skipped and crystal goes offline after that deploy. Eatro itself is unaffected. Run `docker compose up -d --no-deps nginx` in `/var/www/tresto` to bring crystal back.
