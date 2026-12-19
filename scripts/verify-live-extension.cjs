// Read-only, isolated-profile probe. Never use the owner's existing Chrome profile.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { CDP } = require('../tests/browser-layout.cjs');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function main() {
  const executable = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  if (!fs.existsSync(executable)) throw new Error('No configured Chromium executable is available.');
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'student-buddy-live-'));
  const extension = path.resolve(__dirname, '../chrome-extension');
  const child = spawn(executable, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--remote-debugging-port=0', '--user-data-dir=' + profile,
    '--disable-extensions-except=' + extension, '--load-extension=' + extension, 'about:blank'],
  { stdio: 'ignore', windowsHide: true });
  let socket;
  try {
    const file = path.join(profile, 'DevToolsActivePort');
    for (let i = 0; !fs.existsSync(file) && i < 100; i++) await wait(100);
    if (!fs.existsSync(file)) throw new Error('Isolated browser debugging endpoint unavailable.');
    const port = fs.readFileSync(file, 'utf8').split('\n')[0];
    const targets = async () => (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const page = (await targets()).find(target => target.type === 'page');
    socket = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { socket.addEventListener('open', resolve, { once: true }); socket.addEventListener('error', reject, { once: true }); });
    const cdp = new CDP(socket);
    await cdp.send('Page.enable');
    await wait(1500);
    let worker;
    for (const target of (await targets()).filter(target => target.type === 'service_worker' && target.url.startsWith('chrome-extension://'))) {
      const probe = new WebSocket(target.webSocketDebuggerUrl);
      await new Promise((resolve, reject) => { probe.addEventListener('open', resolve, { once: true }); probe.addEventListener('error', reject, { once: true }); });
      const workerCdp = new CDP(probe);
      try {
        if (await workerCdp.evaluate("chrome.runtime.getManifest().name === 'Student Buddy - AI Mentor'")) worker = target;
      } finally { probe.close(); }
      if (worker) break;
    }
    const extensionWorker = !!worker;
    const version = (await cdp.send('Browser.getVersion')).product;
    if (!extensionWorker) {
      console.log(JSON.stringify({ browser: version, installedExtensionVerified: false,
        reason: 'No extension worker loaded via command-line flags. Use Chrome for Testing/Chromium or manual Load unpacked; installed-extension verification is blocked.' }, null, 2));
      return;
    }
    await cdp.send('Page.navigate', { url: 'https://leetcode.com/problems/two-sum/' });
    let state;
    for (let i = 0; i < 40; i++) {
      state = await cdp.evaluate(`({panel:!!document.getElementById('student-buddy-panel'),authButton:!!document.getElementById('sb-login-btn'),statement:!!document.querySelector('[data-track-load="description_content"],.elfjS,.question-content'),challenge:/just a moment|verify you are human/i.test(document.title)})`);
      if (state.panel || state.challenge) break;
      await wait(250);
    }
    let authPage = false;
    if (state.panel && state.authButton) {
      await cdp.click('#sb-login-btn');
      await wait(500);
      authPage = (await targets()).some(target => target.url.startsWith('chrome-extension://') && target.url.endsWith('/auth.html'));
    }
    const accountURL = 'chrome-extension://' + new URL(worker.url).host + '/auth.html';
    const account = await cdp.send('Target.createTarget', { url: accountURL });
    await wait(500);
    const accountTarget = (await targets()).find(target => target.id === account.targetId);
    let accountForm = false;
    if (accountTarget) {
      const accountSocket = new WebSocket(accountTarget.webSocketDebuggerUrl);
      await new Promise((resolve, reject) => { accountSocket.addEventListener('open', resolve, { once: true }); accountSocket.addEventListener('error', reject, { once: true }); });
      const accountCdp = new CDP(accountSocket);
      try { accountForm = await accountCdp.evaluate(`!!document.getElementById('authForm') && document.getElementById('password')?.type==='password'`); }
      finally { accountSocket.close(); }
    }
    console.log(JSON.stringify({ browser: version, extensionWorkerLoaded: extensionWorker,
      liveLeetCodePanel: !!state?.panel, problemStatementElementPresent: !!state?.statement,
      challengeDetected: !!state?.challenge, trustedAuthPageOpened: authPage,
      extensionAuthFormVerified: accountForm,
      liveBackendOrGroqVerified: false }, null, 2));
  } finally { socket?.close(); child.kill(); }
}
main().catch(() => { console.error('Live browser probe could not complete; no installed-extension result is claimed.'); process.exitCode = 1; });
