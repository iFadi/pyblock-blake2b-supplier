const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const { test } = require('node:test')

const validator = '.github/scripts/validate-release-tag.js'

function validate(tag) {
  return spawnSync(process.execPath, [validator], {
    cwd: process.cwd(),
    encoding: 'utf8',
    env: { ...process.env, RELEASE_TAG: tag },
  })
}

test('accepts the exact revision-16 tag', () => {
  const result = validate('v1.0.0-rev16')
  assert.equal(result.status, 0, result.stderr)
  assert.match(result.stdout, /Validated v1\.0\.0-rev16 against package version 1\.0\.0:16/)
})

for (const tag of ['v1.0.0-rev6', 'v1.0.0-rev7', 'v1.0.0-rev8', 'v1.0.0-rev9', 'v1.0.0-rev10', 'v1.0.0-rev11', 'v1.0.0-rev12', 'v1.0.0-rev13', 'v1.0.0-rev14', 'v1.0.0-rev15']) {
  test(`rejects prior revision tag ${tag}`, () => {
    const result = validate(tag)
    assert.notEqual(result.status, 0)
    assert.match(result.stderr, /resolves to 1\.0\.0:(?:6|7|8|9|10|11|12|13|14|15).*declares 1\.0\.0:16/)
  })
}

test('rejects malformed tags', () => {
  const result = validate('v1.0.0-rev16-extra')
  assert.notEqual(result.status, 0)
  assert.match(result.stderr, /must match/)
})

test('rejects a valid-shaped version mismatch', () => {
  const result = validate('v1.0.1-rev16')
  assert.notEqual(result.status, 0)
  assert.match(result.stderr, /resolves to 1\.0\.1:16.*declares 1\.0\.0:16/)
})
