# Multiplayer server deployment

`road-rash-net` runs on vaayu and serves `wss://road-rash.archit.xyz/net` plus
HTTPS `/net/health`. It moved from agnee on December 25, 2026.

## Package and workflow

`server/Dockerfile` builds a stripped Linux amd64 Release daemon with its exact
Git revision. The workflow copies that binary into an archive containing only
`rr-netd`, `Dockerfile` and `app.json`. The runtime uses Debian bookworm's SSL
libraries, runs as uid/gid 999, and has no disc files. Startup health checks use
container port 8081 and `/net/health`; the public check also requires the exact
Git revision. The WebSocket listener is container port 8080.

`net-deploy.yml` streams the archive to `rr-net-deploy@vaayu.exe.xyz` using
`VAAYU_ROAD_RASH_NET_KEY`. That user can only run `deploy.py`, installed root-owned
as `/usr/local/sbin/road-rash-net-deploy`. The helper targets only this app,
validates a bounded code archive and retains Dokku startup checks. How the key is
restricted is described in [WEB_HOSTING.md](../../docs/WEB_HOSTING.md). Changes to
`deploy.py` do not deploy themselves; reinstall it:

```sh
ssh vaayu.exe.xyz 'sudo install -m 755 /dev/stdin /usr/local/sbin/road-rash-net-deploy' < deploy/road-rash-net/deploy.py
```

After deploying, the workflow fetches 341 hash-verified files into `$RUNNER_TEMP`,
mounts them read-only into a separate bot container and runs two real rollback
clients, once with `--no-udp` and once with `--rtc`. Both must produce matching
hashes and agreed official results. This is a short transport/determinism check,
not a completed lap. Game data enters neither the image nor uploaded artifact.

## Provisioning reference (already installed)

```sh
dokku apps:create road-rash-net
dokku domains:set road-rash-net road-rash-net.internal
dokku nginx:set road-rash-net bind-address-ipv4 127.0.0.1
dokku nginx:set road-rash-net bind-address-ipv6 ::1
dokku ports:set road-rash-net http:18080:8080 http:18081:8081
sudo install -d -m 750 -o 999 -g 999 /var/lib/dokku/data/storage/road-rash-net
dokku storage:mount road-rash-net /var/lib/dokku/data/storage/road-rash-net:/data
dokku config:set --no-restart road-rash-net RR_NETD_RTC=0
```

Verified on Dokku 0.38.25 with Nginx as its proxy. The public routes are in
`../vaayu/nginx-locations.conf`, installed under
`/home/dokku/road-rash/nginx.conf.d/`. Dokku owns the loopback listeners and
updates their upstreams on each deploy. Run `nginx -t` before reloading.

## UDP

exe.dev forwards only HTTP(S) and SSH to the VM, so no UDP port is published and
WebRTC is off on the server. To use it again, host this app somewhere with a public
UDP port and restore the port-rotating `deploy.py` from commit `7ef9402`.

## Rollback

Set `RR_NET_DEPLOY_ENABLED` to `false` to stop further deploys. Redeploy the
retained code-only archive for the previous known-good revision through the same
key, and require that revision in health. Failed startup checks retain Dokku's
previous container; a failed post-deploy smoke needs an explicit rollback. Keep
persistent race logs (the daemon prunes after seven days).
