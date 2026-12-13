# Deploying Crystal

Crystal lives in `/var/www/crystal`, next to eatro in `/var/www/tresto`. They share only the host's nginx. Crystal has its own `server_name`, certificate, log files and local port (8090), plus its own Docker containers, network and volume.

The nginx site is kept in this repo: `/etc/nginx/sites-enabled/crystal.conf` is a symlink to `deploy/nginx/crystal.conf`. After a push, `deploy/deploy.sh` pulls the change and reloads nginx, so the server config is never edited by hand.

## One-time setup

```sh
sudo git clone <repo-url> /var/www/crystal
sudo chown -R "$USER": /var/www/crystal
cd /var/www/crystal
cp .env.example .env && nano .env          # DB_PASSWORD, ADMIN_USERNAME, ADMIN_PASSWORD
docker compose up -d --build
curl -I http://127.0.0.1:8090/              # expect HTTP 200

# Certificate first: nginx refuses a site whose certificate files do not exist yet.
# "certonly" leaves every nginx file as it is.
sudo mkdir -p /var/www/certbot
sudo certbot certonly --nginx -d crystal.example.com -d www.crystal.example.com

sudo ln -s /var/www/crystal/deploy/nginx/crystal.conf /etc/nginx/sites-enabled/crystal.conf
sudo nginx -t && sudo systemctl reload nginx
sudo certbot renew --dry-run               # confirm renewal works
```

## Every update

```sh
sh /var/www/crystal/deploy/deploy.sh
```
