# T3 link checker

`t3-links.py` runs on Kvant once a day. It reads `t3 environment list --json` on
every fleet host over SSH, renews a link that expires within seven days by
pairing again at its current address, and sends problems to the ntfy `homelab`
topic. Pairing codes pass between processes through pipes and are never
printed. Laptops are often off, so their links are reported only when they
expire. Surfcult left the mesh in December 2026; add it back to `HOSTS` if it
returns. The receipt is `~/.local/state/t3-links/last.json`.

Install on Kvant:

```sh
install -Dm755 scripts/t3-links/t3-links.py ~/.local/share/t3-links/t3-links.py
sudo install -m644 scripts/t3-links/t3-links.service scripts/t3-links/t3-links.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now t3-links.timer
```

Check without changing links: `python3 ~/.local/share/t3-links/t3-links.py --dry-run`.
The service reads `NTFY_URL` and `NTFY_TOKEN` from `/etc/ntfy-publisher/env`.
