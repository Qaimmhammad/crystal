#!/bin/sh
# Update Crystal on the server after a push:  sh /var/www/crystal/deploy/deploy.sh
# Pulls master, rebuilds the containers, then checks and reloads nginx so
# changes to deploy/nginx/crystal.conf go live too. Eatro is not touched.
set -e

cd "$(dirname "$0")/.."

git pull --ff-only origin master
docker compose up -d --build --remove-orphans

# Reload only if the whole nginx config (eatro included) is valid.
sudo nginx -t
sudo systemctl reload nginx

docker image prune -f >/dev/null
docker compose ps
