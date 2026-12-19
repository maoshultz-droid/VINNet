# Private VINNet deployment

Use Linux x86-64 with Docker Engine 28+, Compose v2, Python 3.10+ and
trusted local [inference artifacts](V17.md). Start with 4 GiB available
RAM and two CPUs. A clone alone lacks the private files. Only load trusted
models because pickle files can execute code.

For lower RAM use, first run `python -m research.runtime_index` on the trusted
build machine with the [research dependencies](V17.md) and original artifacts.
Then stage as below. The optional private descriptor-v1.sqlite file travels
with the 37 inputs. See [memory measurements and refresh instructions](RAM.md).

Run from the checkout on the server with port 3020 free.

```sh
python3 -m research.stage_runtime
docker compose up -d --build --wait --wait-timeout 240
curl -fsS http://127.0.0.1:3020/health
curl -fsS -H 'Content-Type: application/json' -d '{"market":"UA","vin":"KMHD84LF0H"}' http://127.0.0.1:3020/api/v1/decode
```

Staging is a one-time private copy of the 37 benchmark files. It refuses to overwrite
an existing directory. Keep data/staging/runtime private, including when moving it
to a server. To refresh, stop Compose, rename the runtime directory for rollback,
stage again and recreate the container. Never publish the staged files.

For an environment with a private trusted CA bundle, use BuildKit to supply
the verified system bundle during installation without adding it to the image.

```sh
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t vinnet-vinnet .
docker compose up -d --no-build --wait --wait-timeout 240
```

Use the default project name vinnet for these commands. Keep it stable to reuse
the same feedback volume. Check startup with `docker compose logs --tail 30`.
Use `docker compose down` to stop. Adding -v deletes the feedback volume.
Back up the volume while stopped. Previous host feedback stays separate.
[Feedback](V18.md) is pending review and excluded from training.

The web service has no authentication or TLS. Keep its dedicated Docker network
private and publish only to loopback. For remote use, run the following on a
client with SSH access, replacing the login and host.

```sh
ssh -N -L 127.0.0.1:3020:127.0.0.1:3020 user@server
```

Open http://127.0.0.1:3020/ on that client while the tunnel is active.
On a phone use equivalent local forwarding in an SSH client.
