# Browser hosting on vaayu

Production: https://road-rash.archit.xyz — Dokku app `road-rash` on `vaayu`
(exe.dev VM, `ssh vaayu.exe.xyz`, tailnet `ssh exedev@vaayu`), moved from
`agnee` on December 25, 2026. The owner explicitly requested hosting the
original game files on their server on October 25, 2026; that request
supersedes the earlier local-only web deployment policy for this deployment.
Commercial files remain outside Git, CI artifacts and images.

DNS is a Cloudflare `CNAME` to `vaayu.exe.xyz` that must stay **DNS only**:
exe.dev custom domains do not work behind Cloudflare's proxy. exe.dev issues the
certificate, terminates TLS and forwards to port 80 on the VM (`ssh exe.dev share
show vaayu`, `ssh exe.dev domain ls vaayu`). Dokku's Nginx routes by host name.
`deploy/vaayu/nginx-locations.conf` holds the app's
`/home/dokku/road-rash/nginx.conf.d/` includes: the HTTP redirect and the
multiplayer routes. There is no Certbot or host TLS file on vaayu.

## Deployment

`.github/workflows/web-deploy.yml` builds the shared C++ game with pinned
Emscripten 6.0.10 on pushes to main affecting game/build/web/deployment files,
or by manual workflow dispatch. It validates the seven-file code bundle,
packages an Nginx Dockerfile, config, app.json and distribution, and streams
the archive over SSH into `dokku git:from-archive road-rash --`.

`VAAYU_ROAD_RASH_KEY` is a deploy-only key. exe.dev's SSH proxy does not use the
VM's `authorized_keys`, so the restriction works differently from agnee:

- `ssh exe.dev ssh-key add --vm=vaayu --ssh-user=rr-web-deploy KEY` limits the key
  to one Unix user on this VM. exe.dev refuses it for its own CLI and for web
  tokens.
- That user's login shell is `rr-web-deploy-shell`. It ignores the requested
  command and runs one root helper, the only command its sudoers entry allows.
- `rr-deploy-firewall.service` rejects all network connections made by the deploy
  users, so SSH port forwarding cannot reach local services. This matters:
  Shelley on 127.0.0.1:9999 has root on the VM.

Sources are in `deploy/vaayu/`. Protect the key as a production credential.
`VAAYU_KNOWN_HOSTS` pins the Ed25519 host key; the workflow does not trust an
unauthenticated scan.

Dokku healthchecks require both the web endpoint and mounted asset manifest.
The workflow verifies HTTPS health and the exact Git revision, then launches
a fresh Chromium session and checks automatic assets, hash rejection, cache
repair, visible race rendering, keyboard input and nonzero audio. Evidence is
retained as a GitHub Actions artifact for seven days. Deployment jobs serialize.
Failed startup healthchecks preserve the previous container. Post-deployment
browser test failures fail the workflow; they do not automatically roll back.

## Persistent assets

The 341 reference paths total 489,500,591 logical bytes. Store them at
`/var/lib/dokku/data/storage/road-rash-assets`, mounted read-only into the app at
`/srv/game-assets`. Content-addressed filenames are SHA-256 hashes; the
manifest maps original paths to hashes and sizes. Identical content deduplicates.
All files were verified locally and again after transfer. Do not commit them.

To reprovision from the original disc:

```sh
python3 tools/export_web_assets.py ../cdrom/ROADRASH .tools/hosted-game-assets
rsync -az --exclude manifest.json .tools/hosted-game-assets/ --rsync-path='sudo rsync' vaayu.exe.xyz:/var/lib/dokku/data/storage/road-rash-assets/
ssh vaayu.exe.xyz 'sudo tee /var/lib/dokku/data/storage/road-rash-assets/manifest.json.next >/dev/null' < .tools/hosted-game-assets/manifest.json
ssh vaayu.exe.xyz 'cd /var/lib/dokku/data/storage/road-rash-assets && sudo mv manifest.json.next manifest.json'
```

Transfer immutable objects first, then atomically publish the manifest. Keep
old hash files while older clients/deployments might still reference them.

The launcher validates the hosted manifest against compiled reference hashes.
Only fonts load before launch. Other files download on demand, verify SHA-256
and size, then cache in OPFS. Cached bytes are checked on first use each page
session; corrupt/missing data is fetched again. Cache write failures still allow
playing downloaded files. A local asset-free server returning manifest 404 keeps
the original disc import mode. HTTPS and OPFS remain browser requirements.

Releases do not rely on clearing users' caches. Browser engine/app/CSS/reference
files now have content hashes in their filenames and immutable cache headers;
the HTML entrypoint uses no-store. The engine loader embeds the exact hashed
Wasm filename before the loader itself is hashed. This prevents Cloudflare or
browser caches from mixing an older loader with a newly deployed Wasm import
table. CI tests an upgrade from a poisoned, four-hour cached legacy loader
before deployment. The hosted game-assets manifest still revalidates separately.
Servers support byte ranges.
The engine still loads requested media as whole files; this is on-demand file
loading, not progressive video streaming. Startup still needs network access
for the manifest; offline launch is not implemented.

## Operations

```sh
ssh vaayu.exe.xyz 'sudo dokku ps:report road-rash'
ssh vaayu.exe.xyz 'sudo dokku logs road-rash --num 100'
ssh vaayu.exe.xyz 'sudo dokku storage:report road-rash'
curl --fail https://road-rash.archit.xyz/healthz
curl --fail https://road-rash.archit.xyz/revision.txt
```

Native gameplay fidelity gaps remain tracked in CURRENT_STATUS.md; deployment
checks do not establish original-game parity or mobile/Safari acceptance.


## Multiplayer service

Production WebSocket: `wss://road-rash.archit.xyz/net`; health:
`https://road-rash.archit.xyz/net/health`. Dokku app `road-rash-net` runs the
Linux amd64 code-only image with persistent `/data` mounted from
`/var/lib/dokku/data/storage/road-rash-net` (uid/gid 999). The daemon keeps race
logs for seven days. No game files are installed in this app/image. Its Nginx
listeners are loopback-only ports 18080 (WebSocket) and 18081 (health).

vaayu has no public UDP, so the server runs with `RR_NETD_RTC=0` and all races
use WebSocket, which was already the client default. `--rtc` and `?rtc=1` still
work and stay on WebSocket. The agnee UDP measurements and acceptance remain in
VERIFICATION.md and `docs/agent-handoffs/net-rtc-20261027.md`.

See the [runbook](../deploy/road-rash-net/README.md) for the deploy key,
provisioning and rollback.
