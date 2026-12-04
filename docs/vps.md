# VPS Operations

`mandragora-vps` (tailscale `100.84.78.83`, public IP `129.148.45.172`,
SSH alias `opc@mandragora-vps`) is the user's solo-owned production VPS.
Agents may operate it directly for ordinary provisioning and deployment of
the user's own stacks. Routine operations that do not require asking first:

- `ssh opc@mandragora-vps …` for diagnostics, `docker ps`, reading the
  user's own service logs, listing files under `/home/opc/`.
- `sudo mkdir`, `sudo chown opc:opc`, `sudo chmod` to provision new service
  slots at `/home/opc/<slot>/` that the agent is bringing up in the current
  session.
- Deploying served content happens by landing it: `mandragora-switch` deploys
  what it lands, from master, through `nix/hosts/mandragora-vps/deploy-stacks.sh`.
  Never `rsync` into `/home/opc/` by hand: the deploy guard refuses anything
  that is not master's tip and anything older than what is live, and a by-hand
  copy is how a stale worktree once reverted the demo page twice in an hour.
- `docker compose up/down/restart/logs` on slots the agent is bringing up or
  just brought up this session.

## Adding a new public subdomain

The pattern is fully captured by the `demo` and `rule110` stacks in
`nix/hosts/mandragora-vps/compose/`: mirror the compose YAML (caddy labels
handle TLS via the docker-proxy, `seafile-net` is the shared network), commit
it with its hub tile, and land it with `mandragora-switch`: a stack with no
slot on the VPS yet is deployed and brought up by the switch. No nixos rebuild
is required for compose-only changes.
