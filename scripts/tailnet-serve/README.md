# Tailnet serve check

`tailnet-serve.py` runs on Kvant once a day. Agents publish dev servers with
`tailscale serve --bg` and remove the entry with `off` when they stop
(`instructions/WORKING.md`). The check sends itself to each fleet host over SSH,
runs there with `--probe`, and sends two kinds of problem to the ntfy `homelab`
topic:

- a serve entry whose target no longer answers, usually a dev server an agent
  stopped without removing its entry;
- a Linux host whose Tailscale operator is not its agent user (`onnwee`, or
  `patrick` on Sputnik), so agents there cannot run `tailscale serve` without
  sudo.

Soyuz and Sputnik are often off and are skipped when they do not answer. The
receipt, with every host's entries, is `~/.local/state/tailnet-serve/last.json`.

Install on Kvant:

```sh
install -Dm755 scripts/tailnet-serve/tailnet-serve.py ~/.local/share/tailnet-serve/tailnet-serve.py
sudo install -m644 scripts/tailnet-serve/tailnet-serve.service scripts/tailnet-serve/tailnet-serve.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now tailnet-serve.timer
```

Check without alerting: `python3 ~/.local/share/tailnet-serve/tailnet-serve.py --dry-run`.
The service reads `NTFY_URL` and `NTFY_TOKEN` from `/etc/ntfy-publisher/env`.
Remove a stale entry on its host with `tailscale serve --https=<port> off`.
