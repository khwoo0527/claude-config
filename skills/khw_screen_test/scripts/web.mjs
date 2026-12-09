// khw_screen_test 웹 케이스 실행기 — 의존성 없음(Node 22+ 내장 fetch·WebSocket + Edge/Chrome DevTools 프로토콜).
// 임시 프로필로 브라우저를 따로 띄우므로 사용자 브라우저의 쿠키·로그인은 쓰지 않고 페이지만 캡처한다.
//
// 사용: node web.mjs --recipe r.json --case X --out dir [--keep-open] [--headed] [--var k=v ...]
// 치환: ${case} · ${var:이름} · ${env:이름}   단계 문법은 references/steps.md
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const USAGE = 'usage: node web.mjs --recipe r.json --case X --out dir [--keep-open] [--headed] [--var k=v ...]';
function argError(msg) { console.error(`인자 오류: ${msg}`); console.error(USAGE); process.exit(2); }

const argv = process.argv.slice(2);
const opt = { vars: {} };
const needValue = (i, name) => { const v = argv[i]; if (v === undefined || v.startsWith('--')) argError(`${name} 에 값이 없다`); return v; };
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a === '--recipe') opt.recipe = needValue(++i, a);
  else if (a === '--case') opt.caseName = needValue(++i, a);
  else if (a === '--out') opt.out = needValue(++i, a);
  else if (a === '--keep-open') opt.keepOpen = true;
  else if (a === '--headed') opt.headed = true;
  else if (a === '--var') {
    const kv = needValue(++i, a); const k = kv.indexOf('=');
    if (k <= 0) argError(`--var 는 이름=값 형식이어야 한다: ${kv}`);
    opt.vars[kv.slice(0, k)] = kv.slice(k + 1);
  }
  else argError(`모르는 옵션: ${a}`);
}
if (!opt.recipe || !opt.out) argError('--recipe 와 --out 은 필수다');
opt.caseName ??= 'default';

let recipe;
try { recipe = JSON.parse(fs.readFileSync(opt.recipe, 'utf8').replace(/^\uFEFF/, '')); }
catch (e) { argError(`레시피를 읽지 못함: ${opt.recipe} (${e.code ?? e.name})`); }
if (!Array.isArray(recipe?.steps)) argError(`레시피에 steps 배열이 없다: ${opt.recipe}`);
fs.mkdirSync(opt.out, { recursive: true });
const result = { case: opt.caseName, recipe: path.resolve(opt.recipe), pid: null, started: new Date().toISOString(), windows: {}, shots: [], console: [], log: [], error: null };
const log = (m) => { result.log.push(m); console.log(m); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 프로세스 환경변수에 없으면 사용자 환경변수(레지스트리)를 읽는다 — desktop.ps1 과 같은 순서.
// 사용자가 직접 넣은 비밀번호를 Claude Code 재시작 없이 쓰게 한다. 값은 파이프로만 받고 출력하지 않는다.
const userEnvCache = new Map();
function userEnv(n) {
  if (process.platform !== 'win32') return undefined;
  if (!userEnvCache.has(n)) {
    const r = spawnSync('powershell', ['-NoProfile', '-NonInteractive', '-Command',
      "[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Console]::Out.Write([Environment]::GetEnvironmentVariable($env:SCREEN_TEST_ENV_NAME, 'User'))"],
      { env: { ...process.env, SCREEN_TEST_ENV_NAME: n }, encoding: 'utf8', windowsHide: true });
    userEnvCache.set(n, r.status === 0 && r.stdout ? r.stdout : undefined);
  }
  return userEnvCache.get(n);
}

function expand(v) {
  if (typeof v !== 'string') return v;
  return v
    .replaceAll('${case}', opt.caseName)
    .replace(/\$\{var:([^}]+)\}/g, (_, n) => { if (!(n in opt.vars)) throw new Error(`변수 없음: var:${n}`); return opt.vars[n]; })
    .replace(/\$\{env:([^}]+)\}/g, (_, n) => { const e = process.env[n] || userEnv(n); if (!e) throw new Error(`환경변수 없음: ${n} (값은 출력하지 않는다)`); return e; });
}

function findBrowser() {
  const roots = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles, process.env.LOCALAPPDATA].filter(Boolean);
  const c = [
    process.env.SCREEN_TEST_BROWSER,
    recipe.browser,
    ...roots.map((r) => path.join(r, 'Microsoft', 'Edge', 'Application', 'msedge.exe')),
    ...roots.map((r) => path.join(r, 'Google', 'Chrome', 'Application', 'chrome.exe')),
  ].filter(Boolean);
  const f = c.find((p) => fs.existsSync(p));
  if (!f) throw new Error('Edge/Chrome 을 찾지 못함 (recipe.browser 또는 환경변수 SCREEN_TEST_BROWSER 로 지정)');
  return f;
}

let ws, msgId = 0;
const pending = new Map();
function cdp(method, params = {}) {
  const id = ++msgId;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((res, rej) => pending.set(id, { res, rej, method }));
}
async function evaluate(expr) {
  const r = await cdp('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(`스크립트 오류: ${r.exceptionDetails.exception?.description ?? r.exceptionDetails.text}`);
  return r.result.value;
}
const sel = (s) => JSON.stringify(s);
async function waitFor(selector, timeoutMs, text) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const ok = await evaluate(`(() => { const e = document.querySelector(${sel(selector)}); if (!e) return false; const r = e.getBoundingClientRect(); if (r.width === 0 && r.height === 0) return false; return ${text ? `e.innerText.includes(${sel(text)})` : 'true'}; })()`);
    if (ok) return true;
    await sleep(250);
  }
  return false;
}
async function rectOf(selector) {
  return evaluate(`(() => { const e = document.querySelector(${sel(selector)}); if (!e) return null; e.scrollIntoView({block:'center', inline:'center'}); const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, sx: scrollX, sy: scrollY }; })()`);
}
const KEYS = { Enter: 13, Tab: 9, Escape: 27, Backspace: 8, ArrowDown: 40, ArrowUp: 38, ArrowLeft: 37, ArrowRight: 39, Space: 32 };

const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'screen-test-'));
let browser;
try {
  const exe = findBrowser();
  const vp = recipe.viewport ?? { width: 1280, height: 800 };
  const bargs = [`--user-data-dir=${profile}`, '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check', `--window-size=${vp.width},${vp.height}`, 'about:blank'];
  if (!opt.headed) bargs.unshift('--headless=new');
  browser = spawn(exe, bargs, { stdio: 'ignore', detached: false });
  result.pid = browser.pid;
  log(`browser ${path.basename(exe)} pid=${browser.pid}${opt.headed ? ' (headed)' : ''}`);

  const portFile = path.join(profile, 'DevToolsActivePort');
  let port;
  for (let i = 0; i < 100 && !port; i++) { if (fs.existsSync(portFile)) port = fs.readFileSync(portFile, 'utf8').split('\n')[0].trim(); else await sleep(100); }
  if (!port) throw new Error('DevTools 포트를 얻지 못함');
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const page = targets.find((t) => t.type === 'page');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.rej(new Error(`${p.method}: ${m.error.message}`)) : p.res(m.result); return; }
    if (m.method === 'Runtime.exceptionThrown') result.console.push({ level: 'exception', text: m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text });
    if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) result.console.push({ level: m.params.type, text: m.params.args.map((a) => a.value ?? a.description ?? '').join(' ') });
  };
  await cdp('Page.enable'); await cdp('Runtime.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: vp.width, height: vp.height, deviceScaleFactor: vp.scale ?? 1, mobile: false });

  const alias = {};
  let n = 0;
  for (const s of recipe.steps) {
    n++;
    if (s.if && !alias[s.if]) { log(`[${n}] ${s.do} 건너뜀 (if ${s.if} 없음)`); continue; }
    if (s.ifNot && alias[s.ifNot]) { log(`[${n}] ${s.do} 건너뜀 (ifNot ${s.ifNot} 있음)`); continue; }
    switch (s.do) {
      case 'goto': {
        const url = expand(s.url);
        await cdp('Page.navigate', { url });
        const end = Date.now() + (s.timeout ?? 30) * 1000;
        let ready = false;
        while (!(ready = (await evaluate('document.readyState').catch(() => '')) === 'complete') && Date.now() < end) await sleep(200);
        const shown = s.logUrl === false ? '(비공개)' : url;
        if (!ready && !s.optional) throw new Error(`페이지 로드가 끝나지 않음(readyState≠complete): ${shown}`);
        log(`[${n}] goto ${shown}${ready ? '' : ' → 로드 미완료 (optional)'}`);
        break;
      }
      case 'wait': {
        const ok = await waitFor(expand(s.selector), (s.timeout ?? 30) * 1000, s.text && expand(s.text));
        if (s.as) { alias[s.as] = ok; result.windows[s.as] = ok ? { selector: s.selector } : null; }
        if (!ok && !s.optional) throw new Error(`요소가 나타나지 않음: ${s.selector}`);
        log(`[${n}] wait ${s.selector} → ${ok ? '있음' : '없음 (optional)'}`);
        break;
      }
      case 'click': {
        const r = await rectOf(expand(s.selector));
        if (!r) throw new Error(`클릭 대상 없음: ${s.selector}`);
        const x = r.x + r.w / 2, y = r.y + r.h / 2;
        await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
        await cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
        await cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
        log(`[${n}] click ${s.selector}`);
        break;
      }
      case 'type': {
        const target = expand(s.selector);
        await evaluate(`(() => { const e = document.querySelector(${sel(target)}); e.focus(); if ('select' in e) e.select(); })()`);
        if (s.clear !== false) await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Backspace', windowsVirtualKeyCode: 8 }).then(() => cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Backspace', windowsVirtualKeyCode: 8 }));
        await cdp('Input.insertText', { text: expand(s.value) });
        log(`[${n}] type ${s.selector} (값 비공개)`);
        break;
      }
      case 'key': {
        const k = s.key; const code = KEYS[k] ?? k.toUpperCase().charCodeAt(0);
        await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: k, windowsVirtualKeyCode: code, text: k === 'Enter' ? '\r' : undefined });
        await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: k, windowsVirtualKeyCode: code });
        log(`[${n}] key ${k}`);
        break;
      }
      case 'eval': {
        const v = await evaluate(expand(s.js));
        if (s.as) result.windows[`eval:${s.as}`] = v;
        log(`[${n}] eval${s.as ? ` → ${s.as}` : ''}`);
        break;
      }
      case 'sleep': await sleep((s.ms ?? 0) + 1000 * (s.sec ?? 0)); log(`[${n}] sleep`); break;
      case 'capture': {
        const name = expand(s.name ?? 'page');
        const params = { format: 'png', captureBeyondViewport: !!s.fullPage };
        let rect = [0, 0, vp.width, vp.height];
        if (s.selector) {
          const r = await rectOf(expand(s.selector));
          if (!r) throw new Error(`캡처 대상 없음: ${s.selector}`);
          const pad = s.pad ?? 0;
          params.clip = { x: r.x + r.sx - pad, y: r.y + r.sy - pad, width: r.w + pad * 2, height: r.h + pad * 2, scale: 1 };
          rect = [Math.round(r.x - pad), Math.round(r.y - pad), Math.round(r.w + pad * 2), Math.round(r.h + pad * 2)];
        } else if (s.fullPage) {
          const m = await cdp('Page.getLayoutMetrics');
          params.clip = { x: 0, y: 0, width: m.cssContentSize.width, height: m.cssContentSize.height, scale: 1 };
          rect = [0, 0, Math.round(m.cssContentSize.width), Math.round(m.cssContentSize.height)];
        }
        const shot = await cdp('Page.captureScreenshot', params);
        fs.writeFileSync(path.join(opt.out, `${name}.png`), Buffer.from(shot.data, 'base64'));
        result.shots.push({ name, file: `${name}.png`, win: s.selector ?? 'viewport', rect });
        log(`[${n}] capture → ${name}.png`);
        break;
      }
      case 'pause': log(`[${n}] pause — ${s.message ?? ''}`); break;
      default: throw new Error(`알 수 없는 단계: ${s.do}`);
    }
  }
} catch (e) {
  result.error = e.message;
  log(`오류: ${e.message}`);
} finally {
  if (opt.keepOpen) {
    // 같이 보기 모드는 프로필(로그인 쿠키 포함)을 남긴다 — 브라우저를 닫은 뒤 지울 수 있게 경로와 명령을 알린다
    result.profile = profile;
    log(`임시 프로필 남김: ${profile}`);
    log(`브라우저를 닫은 뒤 지우기: Remove-Item -LiteralPath '${profile.replaceAll("'", "''")}' -Recurse -Force`);
  }
  fs.writeFileSync(path.join(opt.out, 'result.json'), JSON.stringify(result, null, 2), 'utf8');
  if (!opt.keepOpen) {
    try { ws?.close(); } catch {}
    try { if (browser?.pid) spawnSync('taskkill', ['/PID', String(browser.pid), '/T', '/F'], { stdio: 'ignore' }); } catch {}
    await sleep(500);
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch {}
    log(`종료 pid=${result.pid}`);
  }
  console.log(`CASE=${result.case} PID=${result.pid} SHOTS=${result.shots.map((s) => s.name).join(',')} CONSOLE_ERRORS=${result.console.length} ERROR=${result.error ?? ''}`);
  process.exit(result.error ? 1 : 0);
}
