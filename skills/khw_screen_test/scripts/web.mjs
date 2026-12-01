// khw_screen_test 웹 케이스 실행기 — 의존성 없음(Node 22+ 내장 fetch·WebSocket + Edge/Chrome DevTools 프로토콜).
// 임시 프로필로 브라우저를 따로 띄우므로 사용자 브라우저의 쿠키·로그인은 쓰지 않고 페이지만 캡처한다.
//
// 사용: node web.mjs --recipe r.json --case X --out dir [--keep-open] [--headed] [--var k=v ...]
// 치환: ${case} · ${var:이름} · ${env:이름}   단계 문법은 references/steps.md
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const argv = process.argv.slice(2);
const opt = { vars: {} };
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a === '--recipe') opt.recipe = argv[++i];
  else if (a === '--case') opt.caseName = argv[++i];
  else if (a === '--out') opt.out = argv[++i];
  else if (a === '--keep-open') opt.keepOpen = true;
  else if (a === '--headed') opt.headed = true;
  else if (a === '--var') { const kv = argv[++i]; const k = kv.indexOf('='); opt.vars[kv.slice(0, k)] = kv.slice(k + 1); }
}
if (!opt.recipe || !opt.out) { console.error('usage: node web.mjs --recipe r.json --case X --out dir'); process.exit(2); }
opt.caseName ??= 'default';
fs.mkdirSync(opt.out, { recursive: true });

const recipe = JSON.parse(fs.readFileSync(opt.recipe, 'utf8').replace(/^\uFEFF/, ''));
const result = { case: opt.caseName, recipe: path.resolve(opt.recipe), pid: null, started: new Date().toISOString(), windows: {}, shots: [], console: [], log: [], error: null };
const log = (m) => { result.log.push(m); console.log(m); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function expand(v) {
  if (typeof v !== 'string') return v;
  return v
    .replaceAll('${case}', opt.caseName)
    .replace(/\$\{var:([^}]+)\}/g, (_, n) => { if (!(n in opt.vars)) throw new Error(`변수 없음: var:${n}`); return opt.vars[n]; })
    .replace(/\$\{env:([^}]+)\}/g, (_, n) => { if (!process.env[n]) throw new Error(`환경변수 없음: ${n} (값은 출력하지 않는다)`); return process.env[n]; });
}

function findBrowser() {
  const c = [
    recipe.browser,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  ].filter(Boolean);
  const f = c.find((p) => fs.existsSync(p));
  if (!f) throw new Error('Edge/Chrome 을 찾지 못함 (recipe.browser 로 지정)');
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
        while (Date.now() < end && (await evaluate('document.readyState').catch(() => '')) !== 'complete') await sleep(200);
        log(`[${n}] goto ${s.logUrl === false ? '(비공개)' : url}`);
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
