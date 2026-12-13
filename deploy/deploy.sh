#!/bin/sh
# Update Crystal on the server after a push:  sh /var/www/crystal/deploy/deploy.sh
# Pulls master, rebuilds crystal's containers, then installs deploy/nginx/crystal.conf
# into eatro's nginx container and reloads it. If the new nginx config fails its
# test, the previous one is put back, so eatro keeps running untouched.
set -e

NGINX_CONTAINER=tresto-nginx-1
LIVE_CONF=/etc/nginx-crystal/crystal.conf   # mounted into that container

cd "$(dirname "$0")/.."

git pull --ff-only origin master
docker compose up -d --build --remove-orphans

if ! cmp -s deploy/nginx/crystal.conf "$LIVE_CONF"; then
    cp "$LIVE_CONF" "$LIVE_CONF.previous"
    # Overwrite in place (same file, not a new one): Docker's single-file
    # mount keeps pointing at the original file.
    cat deploy/nginx/crystal.conf > "$LIVE_CONF"
    if docker exec "$NGINX_CONTAINER" nginx -t; then
        docker exec "$NGINX_CONTAINER" nginx -s reload
        echo "nginx: crystal.conf updated and reloaded."
    else
        cat "$LIVE_CONF.previous" > "$LIVE_CONF"
        echo "nginx: new crystal.conf failed the test; previous version restored." >&2
        exit 1
    fi
fi

docker image prune -f >/dev/null
docker compose ps
