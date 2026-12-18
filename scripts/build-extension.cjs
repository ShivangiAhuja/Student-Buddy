// Build a separate HTTPS release artifact; never edit the development extension.
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const root = path.resolve(__dirname, '..');
const source = path.join(root, 'chrome-extension');
const files = ['manifest.json', 'background.js', 'config.js', 'api-client.js', 'mentor-client.js',
  'content.js', 'styles.css', 'popup.js', 'popup.html', 'auth.html',
  'icons/icon16.png', 'icons/icon48.png', 'icons/icon128.png'];

function validateOrigin(origin) {
  let url;
  try { url = new URL(origin); } catch { throw new Error('Supply a canonical HTTPS backend origin.'); }
  if (url.origin !== origin || url.protocol !== 'https:' || url.username || url.password || url.port ||
      net.isIP(url.hostname) || url.hostname === 'localhost' || !url.hostname.includes('.') ||
      url.hostname.endsWith('.localhost') || url.hostname.endsWith('.local') ||
      url.hostname.split('.').some(label => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(label))) {
    throw new Error('Use an exact public HTTPS hostname without credentials, ports, paths or wildcards.');
  }
  return url;
}

function buildExtension(origin, output = path.join(root, 'dist', 'chrome-extension')) {
  const url = validateOrigin(origin);
  output = path.resolve(output);
  const relative = path.relative(source, output);
  if (!relative || (!relative.startsWith('..' + path.sep) && !path.isAbsolute(relative)) ||
      source.startsWith(output + path.sep) || fs.existsSync(output)) {
    throw new Error('Choose a new output directory outside the source extension; existing files are never overwritten.');
  }
  // Validate every source before creating an artifact. Hidden/private files are never copied.
  for (const file of files) {
    const info = fs.lstatSync(path.join(source, file));
    if (!info.isFile() || info.isSymbolicLink()) throw new Error('Extension assets must be regular files.');
  }
  const manifest = JSON.parse(fs.readFileSync(path.join(source, 'manifest.json'), 'utf8'));
  manifest.host_permissions = [`https://${url.hostname}/*`];
  manifest.content_security_policy.extension_pages = `script-src 'self'; object-src 'none'; connect-src ${origin}`;
  for (const file of files) {
    const target = path.join(output, file);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.copyFileSync(path.join(source, file), target, fs.constants.COPYFILE_EXCL);
  }
  fs.writeFileSync(path.join(output, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  fs.writeFileSync(path.join(output, 'config.js'),
    '// Public build-time configuration. No credentials belong here.\n' +
    `globalThis.StudentBuddyConfig = Object.freeze({ backendOrigin: ${JSON.stringify(origin)}, timeoutMs: 28000 });\n`);
  return output;
}

if (require.main === module) {
  try {
    if (process.argv.length < 3 || process.argv.length > 4) throw new Error('Usage: node scripts/build-extension.cjs https://your-api-host [new-output-directory]');
    console.log('Release artifact:', buildExtension(process.argv[2], process.argv[3]));
  } catch (error) { console.error(error.message); process.exitCode = 1; }
}
module.exports = { buildExtension, validateOrigin };
