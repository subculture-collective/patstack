# Fleet MCP wrappers

`scripts/t3-fleet.py` deploys this directory to `~/.local/share/fleet-mcp` on
every fleet host, and the catalog points client configs at these scripts. Each
wrapper reads its credential from a private file at start, so no secret appears
in client configuration or process arguments. `--install` fetches the pinned
server without starting it.

| Wrapper | Server | Credential |
|---|---|---|
| `gitea-mcp` | gitea-mcp 1.13.0 binary, checked by SHA-256, cached in `~/.cache/fleet-mcp` | `subcult-agent` login in `~/.config/agent-identity/tea/config.yml` |
| `postgres` | Postgres MCP Pro 0.3.0 image by digest, restricted mode, on NUC (other hosts reach it over SSH) | `~/.config/fleet-mcp/pg17-apps-mcp-monitor` on NUC: role `mcp_monitor`, `pg_monitor` only, read-only, 30 s statement timeout |
| `cloudflare` | Cloudflare API MCP (`https://mcp.cloudflare.com/mcp`) through mcp-remote 0.18.1 | read-only API token in `~/.config/fleet-mcp/cloudflare-api-token` |
| `github` | github-mcp-server 1.10.1, installed and run by `mise exec` (OpenCode only) | `GITHUB_PERSONAL_ACCESS_TOKEN` or `gh auth token` |

The Postgres server ignores end of input, so its wrapper forwards input itself
and removes its container when the client goes away; containers left by a
killed wrapper are removed at the next start. Find strays with
`docker ps --filter label=tv.subcult.fleet-mcp=postgres` on NUC.

The Postgres server also exits on request methods its MCP library does not
know, such as the `server/discover` request Copilot CLI sends before
`initialize`. The wrapper answers those requests with "method not found".

Gitea runs with the same write access `tea` has as `subcult-agent`. Add `-r`
(read-only) to its `execve` arguments to limit it to reads.
