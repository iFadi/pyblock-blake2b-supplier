import { VersionInfo } from '@start9labs/start-sdk'

export const current = VersionInfo.of({
  version: '1.0.0:16',
  releaseNotes: [
    'Fixed: the supplier no longer publishes without the node user agent. If the Bitcoin node was still starting when the supplier started, templates went out with a placeholder user agent and PyBLOCK banned the payout address ("node is not Bitcoin Knots"). The supplier now waits for the user agent, reads it again after every node restart, and publishes nothing without it.',
    'From this release on, packages are signed with the StartOS package key published at https://github.com/iFadi/startos-signing-key (Ed25519, SHA256:YuMTiezqh6RusKEu0NorSWgUjBbDbOlHuWBnhmcsaN8). Releases up to 1.0.0:15 were signed with an older key that is no longer used.',
    'Updated the bundled Tor from 0.4.9.14 to 0.4.9.18, now taken from the same Alpine 3.24 release as the base image.',
    'Updated Start SDK from 3.0.6 to 3.1.1 (StartOS 0.4.0.2 baseline unchanged), which brings a fixed zod and the SDK 3.1 health-check polling behavior.',
    'No configuration change and no Tor/clearnet behavior change for operators.',
  ].join('\n'),
  migrations: {
    up: async () => {},
    down: async () => {},
  },
})
