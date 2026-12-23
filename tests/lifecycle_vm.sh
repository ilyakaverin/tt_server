#!/bin/bash
# GitHub-hosted runner only. Guest has no network adapter or shared host mount.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
work=$(mktemp -d)
root="$work/root"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends debootstrap qemu-system-x86 acl
{ sudo debootstrap --variant=minbase --include=systemd-sysv,linux-image-virtual,initramfs-tools,kmod,python3,openssl,curl,iproute2,nftables,ca-certificates \
    noble "$root" https://archive.ubuntu.com/ubuntu/; } >"$work/bootstrap.log" 2>&1 || {
    tail -25 "$work/bootstrap.log"
    sudo tail -20 "$root/debootstrap/debootstrap.log"
    exit 1
}
bash scripts/install-endpoint.sh "$work/endpoint"
sudo mkdir -p "$root/opt/tt-server" "$root/opt/lab"
sudo cp -r lib config scripts systemd tests templates "$root/opt/tt-server/"
sudo cp caddy-build/stock "$root/opt/lab/stock"
sudo cp caddy-build/first/caddy "$root/opt/lab/l4"
sudo cp "$work/endpoint/trusttunnel_endpoint" "$root/opt/lab/endpoint"
sudo tee "$root/etc/systemd/system/lab.service" >/dev/null <<'EOF'
[Unit]
After=network.target
OnFailure=poweroff.target
[Service]
Type=oneshot
WorkingDirectory=/opt/tt-server
ExecStart=/bin/bash tests/lifecycle_guest.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=10min
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl --root="$root" mask serial-getty@ttyS0.service
sudo systemctl --root="$root" enable lab.service
sudo cp -L "$root"/boot/vmlinuz-* "$work/kernel"
sudo cp -L "$root"/boot/initrd.img-* "$work/initrd"
sudo chmod 644 "$work/kernel" "$work/initrd"
truncate -s 4G "$work/disk"
sudo mkfs.ext4 -q -F -d "$root" "$work/disk"
cd "$work"
accel=tcg
if [[ -c /dev/kvm ]]; then
    sudo setfacl -m "u:$(id -u):rw" /dev/kvm
    accel=kvm
fi
echo "Guest acceleration: $accel"
timeout 420 qemu-system-x86_64 -accel "$accel" -m 2048 -smp 2 -display none -serial stdio \
    -monitor none -nic none -kernel kernel -initrd initrd -drive file=disk,format=raw,if=virtio \
    -append 'root=/dev/vda rw console=ttyS0 quiet systemd.show_status=false tt_disposable=1' |
    stdbuf -oL tr -d '\r' | tee serial.log
grep -F 'LAB PASS: reboot and rollback' serial.log
