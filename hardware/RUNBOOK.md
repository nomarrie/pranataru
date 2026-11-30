# PranaTaru Hardware Runbook

## Install On Raspberry Pi

```bash
cd ~/pranataru
bash hardware/install_pi.sh
```

Edit `hardware/.env.local`, then enable the service:

```bash
sudo systemctl enable --now pranataru-gateway@$(whoami).service
```

Installer memasang izin terbatas `/etc/sudoers.d/pranataru-shutdown` untuk perintah poweroff dari gateway. Tidak ada wiring GPIO shutdown tambahan.

## Daily Checks

```bash
systemctl status pranataru-gateway@$(whoami).service
journalctl -u pranataru-gateway@$(whoami).service -n 80 --no-pager
tail -f hardware/logs/gateway.log
sudo visudo -cf /etc/sudoers.d/pranataru-shutdown
```

## Hardware Checks

```bash
ls /dev/spidev0.0
ls /dev/ttyAMA0 /dev/serial0
```

If SPI or UART is missing, run:

```bash
sudo raspi-config
```

Enable SPI and serial hardware. Disable serial login shell.

## Backend Checks

```bash
curl http://BACKEND-IP:3000/api/v1/health
curl http://BACKEND-IP:3000/api/v1/devices
```

The device list should show heartbeat data after the gateway has been running for one heartbeat interval.

## Recovery

Restart service:

```bash
sudo systemctl restart pranataru-gateway@$(whoami).service
```

Inspect local buffer:

```bash
sqlite3 hardware/data/gateway.db "select status, count(*) from readings_outbox group by status;"
```

If backend was offline, pending rows will be sent automatically when the backend is reachable again.

## Remote Safe Shutdown

Pada web PranaTaru, buka panel IoT lalu tekan **Disconnect & Shutdown**. Backend menunggu ACK dari Raspberry Pi sebelum pairing dihapus. Setelah web menyatakan shutdown dimulai, tunggu layar dan LED ACT mati, lalu matikan saklar utama baterai.

Jika Pi tidak merespons dalam sekitar 10 detik, perintah expired dan pairing tetap aktif. Periksa koneksi dan log sebelum mencoba lagi. Jika backend tidak dapat diakses tetapi SSH masih tersedia, jalankan:

```bash
sudo shutdown -h now
```

Jangan langsung memutus baterai selama Raspberry Pi masih berjalan.

## Data Classification

Treat PMS7003 output as `pilot` data unless it has been calibrated against a reference instrument. Use PranaTaru as decision support, not final regulatory measurement.
