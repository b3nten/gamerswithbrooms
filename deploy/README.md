# Hosting gamerswithbrooms.com

Push game changes to GitHub main before deploying. From the repository root on
the Mac, run `make deploy`. Local edits and unpushed commits are excluded.
Keep the terminal connected until you see "Serving" and the release path.
Choose a quiet time because restarting the server ends all rooms.

- `make status` shows the current and previous releases and service state.
- `make rollback` swaps them and restarts the game. Requires two successful releases.
- `./deploy/publish --build-only` verifies the client build without uploading.
- `ssh -i ~/.ssh/droplet root@143.198.65.17 journalctl -u curler -n 50` shows logs.

The Mac needs Git access to origin, stable Rust with wasm32-unknown-unknown,
Trunk, gzip, tar, make and SSH. Override DEPLOY_KEY and DEPLOY_HOST on the
make command line if needed. The default SSH key also grants root access on
this host. Keep it private and never put it in CI.

The Mac fetches main once, builds a clean archive with a separate target/hosting
cache and sends compressed WASM, assets and matching Cargo sources over SSH.
The build also keeps gzip copies of the JavaScript and 3D models alongside
the originals. This uses about 39 MiB per release and lets the server skip
compressing those files each time a player joins.
The droplet needs no GitHub credentials. The release script locks deployments,
tests and builds the server with one job, switches the current symlink, restarts
systemd and compares the served index with the release. On startup failure it
attempts to restore the old release. This check covers local HTTP only.
Check public TLS and gameplay separately. Up to three successful releases
are retained. Check disk space periodically, especially /home/deploy/target.

## Host setup

For a fresh dedicated Ubuntu 24.04 instance with working key-based root SSH,
verify the host fingerprint and a second admin login before changing SSH.
Allow inbound TCP 22, 80 and 443 only. Keep port 8080 private. Use an apex
A record pointing to the server and remove conflicting parking records.

As root, apply Ubuntu updates, install build-essential, curl, ca-certificates,
caddy, unattended-upgrades, sudo and ufw. Create users with
`useradd -m -s /bin/bash deploy` and
`useradd --system --no-create-home --shell /usr/sbin/nologin curler`.
Install stable Rust using rustup's minimal profile as deploy under /home/deploy.
Enable UFW after allowing SSH, HTTP and HTTPS.

Copy this directory to /root/curler and put the deploy **public** key alongside
install as droplet.pub. Run `bash /root/curler/install` as root. This configures
key-only SSH, restricts deploy to curler-release and grants only the game restart
command through sudo. The service needs an initial deployment to start.

Validate the Caddyfile with `caddy validate --adapter caddyfile --config /root/curler/Caddyfile`,
copy it to /etc/caddy/Caddyfile and run `systemctl restart caddy`. The admin
API is disabled. Check certificate issuance with `journalctl -u caddy -n 30`.
Changes to server-side deployment scripts or service files require a separate
admin install. Game deploys never replace those files.
