#!/usr/bin/env bash
# Self-hosted Redis for Jobify on the worker VM. Idempotent: safe to run again.
#   - plain port 6379: worker on this machine (GCP firewall does not open 6379 to the internet)
#   - TLS port 6380:   the Vercel API, with a Let's Encrypt certificate for redis.jingalala.work
#   - one ACL user `jobify` with a random password; the default user is disabled; admin and flush commands blocked
# Prints status only, never the password (it lives in /etc/redis/jobify.pass, root-only).
set -euo pipefail
DOMAIN=redis.jingalala.work
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update -qq
apt-get install -y -qq redis-server certbot >/dev/null
redis-server --version | cut -c1-60

echo "== host firewall (ufw)"
if ufw status 2>/dev/null | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null      # Let's Encrypt HTTP-01 (certificate issue and renewal)
  ufw allow 6380/tcp >/dev/null    # Redis TLS for the Vercel API
  echo "   ufw: 80 and 6380 allowed (6379 stays closed)"
fi

echo "== certificate"
if [ ! -d "/etc/letsencrypt/live/$DOMAIN" ]; then
  certbot certonly --standalone -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --quiet
fi
install -d -o redis -g redis -m 750 /etc/redis/tls
install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/redis-tls.sh <<'HOOK'
#!/bin/sh
# Copy the renewed certificate where Redis (user redis) can read it, then restart Redis.
D=/etc/letsencrypt/live/redis.jingalala.work
install -o redis -g redis -m 640 "$D/fullchain.pem" /etc/redis/tls/fullchain.pem
install -o redis -g redis -m 640 "$D/privkey.pem" /etc/redis/tls/privkey.pem
systemctl restart redis-server
HOOK
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/redis-tls.sh
D=/etc/letsencrypt/live/$DOMAIN
install -o redis -g redis -m 640 "$D/fullchain.pem" /etc/redis/tls/fullchain.pem
install -o redis -g redis -m 640 "$D/privkey.pem" /etc/redis/tls/privkey.pem
systemctl list-timers --all 2>/dev/null | grep -q certbot && echo "   auto-renew timer: present" || echo "   auto-renew timer: MISSING"

echo "== password"
if [ ! -s /etc/redis/jobify.pass ]; then
  umask 077; openssl rand -hex 32 > /etc/redis/jobify.pass
fi
chmod 600 /etc/redis/jobify.pass; chown root:root /etc/redis/jobify.pass
PASS="$(cat /etc/redis/jobify.pass)"

echo "== config"
umask 027
cat > /etc/redis/jobify.conf <<EOF
# Jobify (written by setup_redis.sh). Included at the end of redis.conf, so these win.
bind 0.0.0.0
protected-mode yes
port 6379
tls-port 6380
tls-cert-file /etc/redis/tls/fullchain.pem
tls-key-file /etc/redis/tls/privkey.pem
tls-auth-clients no
tls-protocols "TLSv1.2 TLSv1.3"
user default off
user jobify on >$PASS ~* &* +@all -@admin -flushall -flushdb
maxmemory 256mb
maxmemory-policy noeviction
EOF
chown root:redis /etc/redis/jobify.conf; chmod 640 /etc/redis/jobify.conf
grep -q '^include /etc/redis/jobify.conf' /etc/redis/redis.conf || echo 'include /etc/redis/jobify.conf' >> /etc/redis/redis.conf
systemctl enable --quiet redis-server
systemctl restart redis-server
sleep 1
systemctl is-active redis-server

echo "== self-test"
export REDISCLI_AUTH="$PASS"
echo "   local 6379:    $(redis-cli --user jobify -h 127.0.0.1 -p 6379 --no-auth-warning ping)"
echo "   TLS 6380:      $(redis-cli --user jobify -h "$DOMAIN" -p 6380 --tls --cacert /etc/ssl/certs/ca-certificates.crt --no-auth-warning ping)"
echo "   default user:  $(redis-cli -h 127.0.0.1 -p 6379 --no-auth-warning ping 2>&1 | head -1)"
echo "   flushall:      $(redis-cli --user jobify -h 127.0.0.1 -p 6379 --no-auth-warning flushall 2>&1 | head -1 | cut -c1-60)"
echo "done"
