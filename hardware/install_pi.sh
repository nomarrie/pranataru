#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${PRANATARU_APP_DIR:-$HOME/pranataru}"
INSTALL_USER="${SUDO_USER:-$(whoami)}"
SERVICE_NAME="pranataru-gateway@${INSTALL_USER}.service"

cd "$APP_DIR"

mkdir -p hardware/data hardware/logs

python3 -m pip install -r hardware/requirements.txt --break-system-packages

if [[ ! -f hardware/.env.local ]]; then
  cp hardware/config.example.env hardware/.env.local
  echo "Created hardware/.env.local. Edit API base/key before enabling the service."
fi

# Install sudoers rule for passwordless remote Pi shutdown
if [[ -f hardware/sudoers/pranataru-shutdown ]]; then
  SUDOERS_TMP="$(mktemp)"
  sed "s/__PRANATARU_USER__/${INSTALL_USER}/g" hardware/sudoers/pranataru-shutdown > "$SUDOERS_TMP"
  chmod 0440 "$SUDOERS_TMP"
  sudo visudo -cf "$SUDOERS_TMP"
  sudo mv "$SUDOERS_TMP" /etc/sudoers.d/pranataru-shutdown
  sudo chown root:root /etc/sudoers.d/pranataru-shutdown
fi

SERVICE_TMP="$(mktemp)"
sed "s|/home/%i/pranataru|${APP_DIR}|g" hardware/systemd/pranataru-gateway.service > "$SERVICE_TMP"
sudo mv "$SERVICE_TMP" /etc/systemd/system/pranataru-gateway@.service
sudo chmod 0644 /etc/systemd/system/pranataru-gateway@.service
sudo systemctl daemon-reload

echo "Installed systemd template and sudoers shutdown rule."
echo "Edit:    $APP_DIR/hardware/.env.local"
echo "Enable:  sudo systemctl enable --now $SERVICE_NAME"
echo "Logs:    journalctl -u $SERVICE_NAME -f"
