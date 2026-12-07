<p align="center">
  <img src="icon.svg" alt="PyBLOCK BLAKE2b Supplier Logo" width="21%">
</p>

# PyBLOCK BLAKE2b Supplier on StartOS

> **Retired (December 2026).** PyBLOCK moved its pools to DATUM: miners now build their blocks
> on their own node through their own DATUM gateway, and the Carousel no longer uses templates
> from suppliers. This package therefore has no purpose any more. There will be no further
> releases, it has been removed from the registry `https://start9.asbih.com`, and this
> repository is archived. If you still have it installed, uninstall it; your Bitcoin node is
> not affected. PyBLOCK describes the change and what to run instead on its
> [transition page](https://b.pyblock.xyz:8443/transition.php). The rest of this document
> describes the last release as it was.

> Everything not listed in this document should behave the same as upstream
> PyBLOCK BLAKE2b Supplier. If a feature, setting, or behavior is not mentioned here,
> the upstream documentation is accurate and fully applicable — see the
> Documentation section of `instructions.md` for links.

PyBLOCK BLAKE2b Supplier reads block templates from the Bitcoin node on the same StartOS server
and publishes them to the PyBLOCK Carousel mining pool. The supplier and its StartOS package are
developed together in [this repository](https://github.com/iFadi/pyblock-blake2b-supplier), so
there is no separate upstream project.

The `.s9pk` files of past releases remain on the
[releases page](https://github.com/iFadi/pyblock-blake2b-supplier/releases). They are signed with the key in
[`signing-key.pem`](signing-key.pem), published at
[iFadi/startos-signing-key](https://github.com/iFadi/startos-signing-key).

---

## Table of Contents

- [Image and Container Runtime](#image-and-container-runtime)
- [Volume and Data Layout](#volume-and-data-layout)
- [File Models](#file-models)
- [Dependencies](#dependencies)
- [Network Access and Interfaces](#network-access-and-interfaces)
- [Installation and First-Run Flow](#installation-and-first-run-flow)
- [Actions](#actions)
- [Tasks](#tasks)
- [Health Checks](#health-checks)
- [Backups and Restore](#backups-and-restore)
- [Limitations and Differences](#limitations-and-differences)
- [Quick Reference for AI Consumers](#quick-reference-for-ai-consumers)

---

## Image and Container Runtime

The package builds its own image and runs the supplier as one long-lived Python process, with a
Tor client beside it when Tor is the selected transport.

| Property      | Value                                                                         |
| ------------- | ----------------------------------------------------------------------------- |
| Image source  | Custom `Dockerfile` in this repository, on a digest-pinned Python Alpine base |
| Architectures | x86_64, aarch64                                                               |
| Entrypoint    | Custom: `/usr/local/bin/docker_entrypoint.sh`                                 |
| Subcontainer  | `pyblock-sub`: runs the entrypoint, the supplier loop and the Tor client      |

The entrypoint reads the transport from `config.yaml`. With Tor selected it starts the Tor
client as the unprivileged `tor` user, waits up to a minute for its local SOCKS port, and exits
with an error if the port never opens. It then replaces itself with the supplier
(`python3 -m supplier.main`). The Tor configuration is part of the image and cannot be changed
from the volume: the SOCKS port listens on loopback only and there is no control port.

Every package added to the base image, the Tor package and all Python dependencies are pinned by
version and checksum for both architectures, so a changed artifact stops the build.

## Volume and Data Layout

The package has one volume, which holds the configuration and the supplier's own status files.

| Volume | Mount point    | Contents                                     |
| ------ | -------------- | -------------------------------------------- |
| `main` | `/root/start9` | `config.yaml`, `health.json`, `supplier.pid` |

`health.json` is the state the supplier loop last recorded, with a timestamp; `supplier.pid` is
the process that wrote it. Both are rewritten continuously and carry nothing worth keeping. There
is no database and no `store.json`. Tor keeps its state in `/var/lib/tor` inside the container,
outside the volume, so it is rebuilt on every start.

## File Models

The package owns one configuration file, `config.yaml` on the `main` volume, in YAML. It is
created by the Configure action; nothing is written at install time.

| Key              | Written by                  | Hand edit survives?                                   |
| ---------------- | --------------------------- | ----------------------------------------------------- |
| `payout-address` | Configure action            | Until the next Configure save                         |
| `supplier-name`  | Configure action            | Until the next Configure save                         |
| `rpc-user`       | Configure action            | Until the next Configure save                         |
| `rpc-password`   | Configure action            | Until a Configure save that enters a new password     |
| `network`        | Configure action            | Until the next Configure save                         |
| `rpc-host`       | The package, on every start | No: re-asserted from the Bitcoin dependency's address |
| `rpc-port`       | The package, on every start | No: re-asserted from the Bitcoin dependency's address |

While the Bitcoin dependency is not installed, `rpc-host` and `rpc-port` are left as they were.
Every write replaces the whole file atomically and creates it readable by its owner only,
because it holds the node's RPC password. A hand-edited file is read leniently: a missing or
malformed key falls back to its default, and the supplier validates the result again before
using it, reporting a configuration error in the health check where a value is unusable.

No setting is delivered by environment variable. The supplier reads a few `PYBLOCK_*` variables
that move its file paths and change its Tor and health timeouts; the package sets none of them,
so the built-in defaults always apply.

## Dependencies

The package has one dependency, and it is required: a Bitcoin node on the same server, under
the package id `bitcoind`.

- **Why:** the supplier's only input is `getblocktemplate` from that node, requested with the
  `segwit` and `blake2b` rules. The node must therefore be a BLAKE2b-capable Bitcoin Knots
  build; a node without that rule is installed and running as far as StartOS is concerned, but
  the supplier's health check then fails with `gbt_unsupported`.
- **State required:** the node must be running. No health check of the node is required before
  this service starts; the supplier checks sync state and template support itself.
- **Mounted volumes:** none. The supplier talks to the node over its JSON-RPC interface only,
  at an address resolved from the dependency on every start.
- **Credentials:** not taken from the dependency. The user enters an RPC username and password
  in the Configure action.

## Network Access and Interfaces

The package exposes no interface and opens no listening port; all traffic is outbound.

| Destination           | Transport                              | Purpose                              |
| --------------------- | -------------------------------------- | ------------------------------------ |
| Bitcoin node JSON-RPC | Internal StartOS network               | Sync state, user agent and templates |
| PyBLOCK onion service | The package's own Tor client (default) | Publishing templates                 |
| PyBLOCK pool endpoint | Clearnet HTTP, only when selected      | Publishing templates                 |

PyBLOCK receives the block template, the payout address, the optional supplier name and the
node's user agent string, and nothing else. With Tor selected the supplier never falls back to
clearnet: if no circuit can be built it stops publishing and reports the fault.

## Installation and First-Run Flow

Installation writes no configuration and starts nothing; the service cannot start until the
Configure task has been completed.

1. On install the package raises a critical task that points to the Configure action (see
   [Tasks](#tasks)).
2. The user saves a payout address, the node's RPC username and password and the transport. No
   credential is generated or fetched automatically.
3. On every start the package writes the node's current RPC address into `config.yaml`, then
   launches the supplier. With Tor selected, the supplier proves a circuit to PyBLOCK before
   it publishes anything.

The Configure action is only available while the service is stopped, so a change always takes
effect on the next start.

## Actions

The package has two actions, both user-facing; neither is hidden.

**Configure** (`config`)

- **When to run it:** at first setup, and later to change the payout address, supplier name,
  RPC credentials or transport, for example after the node's RPC password was changed.
- **What it changes:** `config.yaml` on the `main` volume. An empty password field keeps the
  stored password; a filled one replaces it exactly as typed.
- **Cost:** instant, but the service must be stopped first, so publishing pauses for as long as
  the service stays stopped.
- **Repeat safety:** safe to repeat; saving the same values again changes nothing.
- **What happens next:** nothing until the service is started; the new values apply from that
  start.
- **Outputs:** none. The stored RPC password is never shown or prefilled.

**Supplier Dashboard** (`dashboard-url`)

- **When to run it:** to check from PyBLOCK's side whether templates are arriving.
- **What it changes:** nothing; it only reads `config.yaml`.
- **Cost:** instant, with no effect on the running service.
- **Repeat safety:** safe to repeat at any time.
- **Outputs:** the address of the supplier's public status page on PyBLOCK, derived from the
  saved payout address, as a copyable value. If no valid payout address is stored it returns an
  explanation instead of an address.

## Tasks

The package creates one task, and it blocks startup until it is cleared.

- **What raises it:** at install, update or restore, `config.yaml` lacks a payout address, an
  RPC username or an RPC password.
- **Severity:** `critical`. The service cannot be started while it is open.
- **What clears it:** running the Configure action successfully. It does not return afterwards
  unless one of the three values is later removed from the file by hand.
- **Where it appears:** on this service's own page. The package creates no task on the Bitcoin
  node.

## Health Checks

The package has one check, `primary`, shown as "PyBLOCK Publisher". It reports the state the
supplier loop last recorded, and it succeeds only while that record is at most a minute old and
the process that wrote it is still alive.

| Recorded state        | Result   | What it means and what to do                                                                                                                                                                                 |
| --------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `healthy_active`      | Success  | PyBLOCK accepted the most recent template.                                                                                                                                                                   |
| `starting`            | Starting | The supplier is up but has not published yet. Normal for the first minutes, longer while Tor builds a circuit.                                                                                               |
| `node_unsynced`       | Loading  | The node is still syncing or its block tip trails its headers. Wait; publishing resumes by itself.                                                                                                           |
| `node_unavailable`    | Failure  | The node's RPC is unreachable, refused the credentials, or its user agent is not readable yet. Right after a node restart this clears by itself; otherwise check the RPC username and password in Configure. |
| `gbt_unsupported`     | Failure  | The node rejected the `blake2b` template rule: it is not a BLAKE2b-capable build. Replace the node.                                                                                                          |
| `tor_unavailable`     | Failure  | The local Tor client is not running or cannot build a circuit. The supplier keeps retrying; a restart of the service starts Tor afresh.                                                                      |
| `pyblock_unreachable` | Failure  | Tor works, but PyBLOCK's onion service did not answer. Usually a fault on the pool's side; wait.                                                                                                             |
| `pyblock_rejected`    | Failure  | PyBLOCK refused the template; the message carries the pool's reason. See below.                                                                                                                              |
| `config_error`        | Failure  | A stored value is missing or invalid; the message names it. Stop the service and run Configure.                                                                                                              |

A failure that says the health state is stale or unavailable means the supplier process itself
has stopped or hung; the service log shows why.

The most common `pyblock_rejected` reason is a template that contains data-carrier (OP_RETURN)
transactions, which PyBLOCK's spam filter refuses. The fix is on the node, not in this package:
turn off relaying of such transactions (`datacarrier=0`) on the node this service depends on,
then restart that node. If the server runs more than one Bitcoin node, the setting must be
changed on the one with the package id `bitcoind`.

## Backups and Restore

The `main` volume is copied wholesale; there is no database to dump.

A backup therefore contains `config.yaml`, including the payout address and the node's RPC
password, plus the two status files, which are overwritten on the first start. Nothing is
excluded. A restored instance needs no reconfiguration: the Configure task is not raised
because the file is complete, and the node's RPC address is resolved again on start. It does
need the Bitcoin node to be installed, running and still accepting the stored credentials. Tor
state is not backed up, so the first start after a restore builds new circuits.

## Limitations and Differences

The following is unavailable or deliberately restricted.

1. Only a node on the same StartOS server can be used. There is no setting for a remote node:
   an RPC address entered by hand would put a third party between the supplier and the
   templates that carry the payout address.
2. The node's RPC host and port are shown in the Configure form but cannot be edited.
3. RPC credentials are not obtained from the node automatically; the user enters them, and must
   enter them again after changing them on the node.
4. The package cannot change settings on the node. Settings PyBLOCK requires of the node are
   described in `instructions.md` and must be applied there.
5. Configuration can only be changed while the service is stopped.
6. The Tor configuration is fixed in the image: no bridges, no custom Tor settings, and no use
   of the Tor service on the StartOS server.
7. There is no web interface. Status is the health check, the service log and the Supplier
   Dashboard action.
8. A Bitcoin node without BLAKE2b template support satisfies the dependency in StartOS but not
   in practice; the service then stays unhealthy.
9. The payout split is set by the pool operator. The package neither enforces nor guarantees it.

---

## Quick Reference for AI Consumers

```yaml
package_id: pyblock-blake2b-supplier
image: dockerBuild (Dockerfile in this repository)
architectures: [x86_64, aarch64]
subcontainers: [pyblock-sub]
volumes:
  main: /root/start9
file_models:
  - config.yaml
startos_managed_env_vars: []
dependencies: [bitcoind]
interfaces: {}
actions:
  - config
  - dashboard-url
tasks:
  - { action: config, severity: critical }
health_checks:
  - primary
```
