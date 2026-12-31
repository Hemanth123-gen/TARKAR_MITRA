#!/usr/bin/env bash
# Takrar Mitra - one-time server setup + hardening (Ubuntu 24.04, x64 or ARM).
# Run on the server:  sudo bash server_setup.sh <login-user>
# Safe to run again (every step checks before it changes anything).
set -euo pipefail
APP_USER="${1:-${SUDO_USER:-ubuntu}}"
APP_DIR=/opt/takrar
log() { echo -e "\n=== $* ==="; }

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive

log "1/8 System updates"
apt-get update -q
apt-get -yq -o Dpkg::Options::=--force-confold upgrade
apt-get -yq install ca-certificates curl gnupg ufw fail2ban unattended-upgrades jq cron

log "2/8 Automatic security updates"
cat >/etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
# Never reboot on its own during the hackathon; we reboot by hand if needed.
sed -i 's|^//\?Unattended-Upgrade::Automatic-Reboot .*|Unattended-Upgrade::Automatic-Reboot "false";|' /etc/apt/apt.conf.d/50unattended-upgrades || true

log "3/8 SSH hardening (key-only, no root login)"
cat >/etc/ssh/sshd_config.d/10-takrar.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
MaxAuthTries 3
LoginGraceTime 30
X11Forwarding no
AllowAgentForwarding no
EOF
sshd -t && systemctl reload ssh

log "4/8 Firewall: only 22, 80, 443 + 8443 (AI worker, mutual TLS)"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 8443/tcp   # AI worker link: Caddy accepts only our client certificates here
ufw --force enable
# Oracle images ship iptables REJECT rules that block 80/443 even when UFW allows them.
if iptables -S INPUT 2>/dev/null | grep -q "REJECT --reject-with icmp-host-prohibited"; then
  iptables -I INPUT 1 -p tcp --dport 80 -j ACCEPT
  iptables -I INPUT 1 -p tcp --dport 443 -j ACCEPT
  iptables -I INPUT 1 -p tcp --dport 8443 -j ACCEPT
  command -v netfilter-persistent >/dev/null && netfilter-persistent save || true
fi

log "5/8 fail2ban (blocks repeated SSH login attempts)"
cat >/etc/fail2ban/jail.d/sshd.local <<'EOF'
[sshd]
enabled = true
maxretry = 5
findtime = 10m
bantime = 1h
EOF
systemctl enable --now fail2ban
systemctl restart fail2ban

log "6/8 Docker Engine + Compose (official Docker repository)"
if ! command -v docker >/dev/null; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get -yq install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
# Keep container logs small so the disk never fills up.
cat >/etc/docker/daemon.json <<'EOF'
{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "3" } }
EOF
systemctl enable --now docker
systemctl restart docker
usermod -aG docker "$APP_USER"
# Docker publishes ports past UFW; our compose file only publishes 80/443/8443 (+ Mailpit on 127.0.0.1).

log "7/8 Swap (safety net for memory spikes)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi
sysctl -w vm.swappiness=10 >/dev/null
echo "vm.swappiness=10" >/etc/sysctl.d/99-takrar.conf

log "8/8 App folder + time"
timedatectl set-timezone UTC
mkdir -p "$APP_DIR" /opt/takrar-staging /opt/takrar-backups /opt/takrar-models
chown "$APP_USER:$APP_USER" "$APP_DIR" /opt/takrar-staging /opt/takrar-backups
chmod 750 "$APP_DIR"
chmod 700 /opt/takrar-backups

echo
echo "DONE. Docker: $(docker --version)"
echo "      Compose: $(docker compose version)"
echo "      Firewall:"; ufw status | sed 's/^/        /'
echo "Log out and back in once so '$APP_USER' can use docker without sudo."
