# AGENTS.md

This is a StartOS service-package repository — it builds a `.s9pk` for StartOS.

Develop it inside a StartOS packaging workspace created by `start-cli s9pk init-workspace`,
which provides the packaging guide and agent context one level up. If you're reading this in a
bare clone with no workspace, the full guide is at <https://docs.start9.com/packaging>.

`CONTRIBUTING.md` holds the build commands, the release runbook and the dependency-lock
procedure; `UPDATING.md` holds the version bump. What follows is only what those do not say.

- The package and the supplier it runs are one project: `supplier/` (Python) is the service,
  `startos/` the packaging. There is no upstream image to bump.
- A release is never built by a tag push. `release-stage.yml` builds and signs once,
  `release-promote.yml` publishes those exact bytes, both by manual dispatch. The signing secret
  exists only in the `release-staging` environment; never reference it from another workflow or
  job, and never add it as a repository secret.
- The version is named in several places that tests keep in step (`startos/versions/current.ts`,
  both release workflows, the tests under `.github/scripts/`). `npm test` fails until they agree.
- Every external action is pinned to a commit SHA and every image, APK and Python dependency to
  a digest or hash, for both architectures. A bump without its hash evidence fails the lock
  tests; that is intended.
- `Makefile` overrides `JS_BUNDLE` to fix file modes in the packed JavaScript. Removing it
  ships a package StartOS cannot load.
- Never log or return configuration values. `config.yaml` holds the node's RPC password; the
  Configure form must not prefill it, and error text from reading the file must not reach the
  UI or the logs.
- Tor mode must fail rather than fall back to clearnet, and the supplier must not publish
  before it has read the node's user agent: PyBLOCK bans the payout address otherwise.
- Do not add a remote-node setting. The RPC address comes from the `bitcoind` dependency only.

## Known gaps against the packaging guide

The package is distributed through the maintainer's registry, not the Start9 Community
Registry. Submitting it there waits for a BLAKE2b-capable `bitcoind` on a Start9 registry.
Until then the gaps below are closed step by step, each with the release it fits; do not
"fix" them in an unrelated change.

- SDK major version behind the current one. The bump raises the minimum StartOS version, so it
  gets its own release and a test install.
- Release tags are `v<version>-rev<n>`; the guide wants `v<version>_<n>`. Changing it touches
  the tag validator, its tests, both release workflows and the tag ruleset on GitHub.
- The guide's five workflows are absent. They are to be added beside the existing pipeline,
  with the publishing ones limited to the `Start9-Community` organization.
- Translations exist for `en_US` only, and `startos/i18n/` predates the template layout.
- `instructions.md` has no `## Documentation` section and still carries health and uninstall
  sections that belong in `README.md`.
- Release notes and the long description name versions and build internals; user-facing text
  says "Bitcoin Knots" where the guide wants "Bitcoin".
- `CHANGELOG.md` and `CONTRIBUTING.md` are not part of the guide's layout. They stay while this
  repository is the upstream; they are folded into release notes and this file on submission.
- RPC credentials are typed in by the user instead of being taken from the dependency.
