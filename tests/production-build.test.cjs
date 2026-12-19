const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const { buildExtension, validateOrigin } = require('../scripts/build-extension.cjs');

test('HTTPS release build pins origin/permissions/CSP and preserves development configuration', () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'student-buddy-build-'));
  const source = path.resolve(__dirname, '../chrome-extension/config.js');
  const before = fs.readFileSync(source, 'utf8');
  const destination = path.join(temp, 'release');
  buildExtension('https://buddy-test.example.com', destination);
  const manifest = JSON.parse(fs.readFileSync(path.join(destination, 'manifest.json')));
  assert.deepEqual(manifest.host_permissions, ['https://buddy-test.example.com/*']);
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.content_security_policy.extension_pages,
    "script-src 'self'; object-src 'none'; connect-src https://buddy-test.example.com");
  const context = vm.createContext({});
  vm.runInContext(fs.readFileSync(path.join(destination, 'config.js'), 'utf8'), context);
  assert.equal(context.StudentBuddyConfig.backendOrigin, 'https://buddy-test.example.com');
  assert.equal(context.StudentBuddyConfig.timeoutMs, 28000);
  assert.equal(fs.readFileSync(source, 'utf8'), before);
  assert.equal(fs.existsSync(path.join(destination, '.env')), false);
  assert.ok(fs.existsSync(path.join(destination, 'icons/icon48.png')));
  assert.throws(() => buildExtension('https://buddy-test.example.com', destination), /never overwritten/);
});

test('release build rejects unsafe origins and source output paths', () => {
  for (const origin of ['http://api.example.com', 'https://api.example.com/', 'https://api.example.com/path',
    'https://user:password@api.example.com', 'https://*.example.com', 'https://localhost',
    'https://127.0.0.1', 'https://foo.local', 'https://api.example.com:8443',
    'https://api.example.com?token=test', 'https://api.example.com#fragment']) {
    assert.throws(() => validateOrigin(origin));
  }
  assert.throws(() => buildExtension('https://api.example.com', path.resolve(__dirname, '../chrome-extension/new-build')));
});
