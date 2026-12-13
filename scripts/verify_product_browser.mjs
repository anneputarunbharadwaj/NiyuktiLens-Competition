// Use Node's WebSocket and an installed Chromium-family browser. No npm install.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { once } from "node:events";

const base = new URL(process.argv[2] || "http://127.0.0.1:8766");
assert.equal(base.hostname, "127.0.0.1", "Use the isolated loopback demonstration");
assert.equal(base.protocol, "http:");
const screenshots = process.argv[3] && resolve(process.argv[3]);
const browser = [
  process.env.NIYUKTILENS_BROWSER_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome", "/usr/bin/chromium", "/opt/google/chrome/chrome",
].find((candidate) => candidate && existsSync(candidate));
assert.ok(browser, "Set NIYUKTILENS_BROWSER_PATH to an installed Chrome, Edge or Chromium executable");
const pause = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds));

async function waitFor(check, description) {
  const deadline = Date.now() + 12_000;
  while (Date.now() < deadline) {
    try {
      const result = await check();
      if (result) return result;
    } catch (error) {
      if (error instanceof SyntaxError) throw error;
    }
    await pause(80);
  }
  throw new Error("Timed out: " + description);
}

class Page {
  constructor(socket) {
    this.socket = socket;
    this.id = 0;
    this.pending = new Map();
    this.failures = [];
    this.requests = new Set();
    socket.addEventListener("message", ({data}) => {
      const message = JSON.parse(data);
      const waiter = this.pending.get(message.id);
      if (waiter) {
        this.pending.delete(message.id);
        clearTimeout(waiter.timer);
        if (message.error) waiter.reject(new Error(message.error.message));
        else waiter.accept(message.result);
      }
      if (message.method === "Runtime.exceptionThrown") {
        this.failures.push(message.params.exceptionDetails.text);
      }
      if (message.method === "Network.requestWillBeSent") {
        this.requests.add(message.params.request.url);
      }
    });
  }
  command(method, params = {}) {
    const id = ++this.id;
    return new Promise((accept, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error("Browser command timed out: " + method));
      }, 10_000);
      this.pending.set(id, {accept, reject, timer});
      this.socket.send(JSON.stringify({id, method, params}));
    });
  }
  async evaluate(expression) {
    const result = await this.command("Runtime.evaluate", {
      expression, awaitPromise: true, returnByValue: true,
    });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description);
    return result.result.value;
  }
  async wait(expression, label = expression) {
    return waitFor(() => this.evaluate(expression), label);
  }
  async set(selector, value, event = "change") {
    await this.evaluate(`(() => {
      const input = document.querySelector(${JSON.stringify(selector)});
      input.value = ${JSON.stringify(value)};
      input.dispatchEvent(new Event(${JSON.stringify(event)}, {bubbles: true}));
    })()`);
  }
  async click(selector) {
    const target = JSON.stringify(selector);
    await this.wait(`document.querySelector(${target})?.getClientRects().length`);
    const point = await this.evaluate(`(() => {
      const node = document.querySelector(${target});
      node.scrollIntoView({block: "center"});
      const box = node.getBoundingClientRect();
      return {x: box.left + box.width / 2, y: box.top + box.height / 2};
    })()`);
    await this.command("Input.dispatchMouseEvent", {type: "mousePressed", ...point, button: "left", clickCount: 1});
    await this.command("Input.dispatchMouseEvent", {type: "mouseReleased", ...point, button: "left", clickCount: 1});
  }
  async key(key, virtual) {
    const text = key === "Enter" ? "\r" : undefined;
    for (const type of [text ? "keyDown" : "rawKeyDown", "keyUp"]) {
      await this.command("Input.dispatchKeyEvent", {
        type, key, code: key, windowsVirtualKeyCode: virtual,
        text: type === "keyDown" ? text : undefined,
      });
    }
  }
  async viewport(width, height) {
    await this.command("Emulation.setDeviceMetricsOverride", {
      width, height, deviceScaleFactor: 1, mobile: false, screenWidth: width, screenHeight: height,
    });
    await this.evaluate("window.scrollTo(0, 0); document.fonts.ready.then(() => true)");
  }
  async route(hash, title) {
    await this.evaluate(`location.hash = ${JSON.stringify(hash)}`);
    await this.heading(title);
  }
  async heading(title) {
    await this.wait(`document.querySelector("main h1")?.textContent === ${JSON.stringify(title)}`, title);
  }
  async capture(name) {
    if (!screenshots) return;
    await this.evaluate("window.scrollTo(0,0); new Promise(requestAnimationFrame).then(() => true)");
    const image = await this.command("Page.captureScreenshot", {format: "png", fromSurface: true});
    await writeFile(join(screenshots, name + ".png"), Buffer.from(image.data, "base64"));
  }
}

const checks = [];
const check = (name) => checks.push(name);
const profile = await mkdtemp(join(tmpdir(), "niyuktilens-browser-"));
const chrome = spawn(browser, [
  "--headless=new", "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
  "--disable-background-networking", "--disable-extensions", "--no-first-run", "--no-default-browser-check",
  "--user-data-dir=" + profile, "about:blank",
], {stdio: "ignore", windowsHide: true});
let socket;
try {
  if (screenshots) await mkdir(screenshots, {recursive: true});
  const port = await waitFor(async () =>
    (await readFile(join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0], "browser debug endpoint");
  const tabs = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  socket = new WebSocket(tabs.find((tab) => tab.type === "page").webSocketDebuggerUrl);
  await once(socket, "open");
  const page = new Page(socket);
  for (const domain of ["Page", "Runtime", "Network", "Accessibility"]) await page.command(domain + ".enable");
  await page.viewport(1440, 960);
  await page.command("Page.navigate", {url: base.href});
  await page.heading("Recruitment eligibility workspace");
  await page.wait('document.querySelector(".metric-grid").textContent.includes("197")');
  await page.capture("workspace-desktop");
  check("overview and pinned metrics");

  await page.key("Tab", 9);
  assert.ok(await page.evaluate('document.activeElement.classList.contains("skip-link")'));
  await page.key("Enter", 13);
  assert.equal(await page.evaluate("document.activeElement.id"), "workspace");
  check("keyboard skip link and focus");
  await page.click('.hero a[href="#notices"]');
  await page.heading("Recruitment notifications");
  assert.equal(await page.evaluate('document.querySelectorAll(".notice-card").length'), 3);
  await page.set("#notice-query", "piA-demo", "input");
  assert.equal(await page.evaluate('document.querySelectorAll(".notice-card").length'), 1);
  await page.click(".filter-bar button");
  assert.equal(await page.evaluate('document.querySelectorAll(".notice-card").length'), 3);
  await page.set("#notice-query", "piA-demo", "input");
  await page.set("#notice-track", "Rail operations");
  await page.wait('document.querySelector("main").textContent.includes("No matching notifications")');
  await page.click(".empty button");
  await page.set("#notice-window", "BEFORE_OPEN");
  assert.equal(await page.evaluate('document.querySelector(".notice-heading").textContent'), "Records Assistant");
  await page.set("#notice-window", "");
  check("search, type, window filters and empty-state reset");

  await page.click('a[href="#assessment/rail-operations"]');
  await page.heading("Assistant Loco Pilot");
  const ax = await page.command("Accessibility.getFullAXTree");
  assert.ok(ax.nodes.some((node) => node.role?.value === "combobox" &&
    node.name?.value === "Vacancy category"));
  await page.evaluate('document.querySelector("form button[type=submit]").focus()');
  await page.key("Enter", 13);
  try {
    await page.wait('document.querySelectorAll(".result-version").length === 2', "two edition results");
  } catch (error) {
    const detail = await page.evaluate(`({
      focused: document.activeElement?.id || document.activeElement?.tagName,
      assessment: document.querySelector("section[aria-label='Assessment results']")?.textContent,
    })`);
    throw new Error(error.message + " " + JSON.stringify(detail));
  }
  assert.equal(await page.evaluate("document.activeElement.id"), "assessment-results-heading");
  assert.deepEqual(await page.evaluate(`[...document.querySelectorAll(".result-version")].map(
    node => node.querySelector(".findings .badge").textContent
  )`), ["Outside demo rule", "Meets demo check"]);
  assert.ok(await page.evaluate('document.querySelector(".result-summary").textContent.includes("Needs verification")'));
  await page.capture("assessment-desktop");
  check("profile form labels and amendment replay");
  await page.set("#profile-preset", "missing");
  assert.equal(await page.evaluate('document.querySelectorAll(".result-version").length'), 0);
  assert.ok(await page.evaluate('document.querySelector("#profile-award").disabled'));
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelectorAll(".findings .warn").length >= 3', "unknown input results");
  await page.command("Network.setBlockedURLs", {urls: ["*/api/demo/assessment"]});
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelector("[role=alert]")?.textContent.includes("could not run")');
  await page.command("Network.setBlockedURLs", {urls: []});
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelectorAll(".result-version").length === 2', "successful retry");
  await page.evaluate(`window.demoFetch = window.fetch;
    window.fetch = (url, options) => String(url).endsWith("/assessment")
      ? Promise.resolve(new Response(JSON.stringify({mode:"OFFICIAL", decision:"ELIGIBLE"})))
      : window.demoFetch(url, options)`);
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelector("[role=alert]")?.textContent.includes("response did not match")');
  assert.equal(await page.evaluate('document.querySelectorAll(".result-version").length'), 0);
  await page.evaluate("window.fetch = window.demoFetch; delete window.demoFetch");
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelectorAll(".result-version").length === 2', "response guard recovery");
  check("mismatched response stays unavailable");
  check("missing facts, stale result removal, failure and retry");

  await page.evaluate(`window.demoFetch = window.fetch;
    window.fetch = async (url, options) => {
      const response = await window.demoFetch(url, options);
      if (!String(url).endsWith("/assessment")) return response;
      const report = await response.json();
      report.versions[1].checks = report.versions[1].checks.filter(row => row.id !== "age");
      return new Response(JSON.stringify(report));
    }`);
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelector("[role=alert]")?.textContent.includes("response did not match")');
  await page.evaluate("window.fetch = window.demoFetch; delete window.demoFetch");
  await page.route("overview", "Recruitment eligibility workspace");
  await page.route("assessment/rail-operations", "Assistant Loco Pilot");
  assert.equal(await page.evaluate('document.querySelectorAll(".result-version").length'), 0);
  await page.click('form button[type="submit"]');
  await page.wait('document.querySelectorAll(".result-version").length === 2');
  check("incomplete assessment results cannot poison the cache");

  await page.click('.result-version:last-child a[href="#evidence/rail-operations/rail-operations-age-rev"]');
  await page.heading("Evidence & amendments");
  assert.ok(await page.evaluate('document.querySelector("blockquote").textContent.includes("18–33")'));
  assert.equal(await page.evaluate('document.querySelectorAll(".timeline li").length'), 2);
  assert.ok(await page.evaluate('document.querySelector(".citation-meta").textContent.includes("rail-operations-corrigendum")'));
  await page.capture("evidence-desktop");
  await page.click('main a[href="#assessment/rail-operations/results"]');
  await page.heading("Assistant Loco Pilot");
  await page.wait('document.querySelectorAll(".result-version").length === 2', "retained assessment");
  assert.equal(await page.evaluate("document.activeElement.id"), "assessment-results-heading");
  check("return to existing result from its citation");
  await page.route("evidence/rail-operations/unknown", "Evidence & amendments");
  await page.wait('document.querySelector("main").textContent.includes("Citation unavailable")');
  await page.set("#evidence-scope", "infrastructure");
  await page.wait('document.querySelector("main").textContent.includes("This fictional notice has no amendments.")');
  check("exact citation, unavailable citation and single-edition timeline");

  await page.evaluate(`window.demoFetch = window.fetch;
    window.citationFailure = "scope";
    window.fetch = async (url, options) => {
      if (!String(url).includes("/sources/")) return window.demoFetch(url, options);
      if (window.citationFailure === "service") return new Response("{}", {status: 503});
      const response = await window.demoFetch(url, options);
      const citation = await response.json();
      if (window.citationFailure === "scope") citation.notice = "infrastructure";
      else citation.page += 1;
      return new Response(JSON.stringify(citation));
    }`);
  await page.route("evidence/rail-operations/rail-operations-age-rev", "Evidence & amendments");
  const citationRetry = () => page.wait('document.querySelector("[role=alert]") && document.querySelector("#active-citation").textContent === "Citation could not load"');
  await citationRetry();
  await page.evaluate('window.citationFailure = "page"');
  await page.click('main button[type="button"]');
  await citationRetry();
  await page.evaluate('window.citationFailure = "service"');
  await page.click('main button[type="button"]');
  await citationRetry();
  assert.equal(await page.evaluate("document.activeElement.id"), "active-citation");
  await page.evaluate(`window.fetch = window.demoFetch;
    delete window.demoFetch;
    delete window.citationFailure;
    document.querySelector('main button[type="button"]').focus()`);
  await page.key("Enter", 13);
  await page.wait('document.querySelector("blockquote")?.textContent.includes("18–33")');
  assert.equal(await page.evaluate("document.activeElement.id"), "active-citation");
  check("wrong citation scope and page are withheld and keyboard retry recovers");

  await page.click('.nav a[href="#verification"]');
  await page.heading("Research & verification");
  assert.ok(await page.evaluate('document.querySelector(".gate-list").textContent.includes("52 frozen, unanswered cases")'));
  await page.click('.nav a[href="#approval"]');
  await page.heading("Rule approval desk");
  assert.ok(await page.evaluate('document.querySelector("main button").disabled'));
  await page.click(".approval-list a");
  await page.wait('document.querySelector(".citation-meta")?.textContent.includes("§4")');
  check("verification and approval desk navigation");

  await page.route("missing-page", "Page unavailable");
  await page.click('main a[href="#notices"]');
  await page.heading("Recruitment notifications");
  check("unavailable page and recovery");

  for (const width of [768, 360]) {
    await page.viewport(width, 900);
    for (const [route, title] of [
      ["overview", "Recruitment eligibility workspace"], ["notices", "Recruitment notifications"],
      ["assessment/infrastructure", "Junior Technical Assistant"], ["evidence", "Evidence & amendments"],
      ["verification", "Research & verification"], ["approval", "Rule approval desk"],
    ]) {
      await page.route(route, title);
      assert.ok(await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width + ": " + route);
    }
  }
  await page.route("overview", "Recruitment eligibility workspace");
  await page.wait('document.querySelector(".metric-grid").textContent.includes("197")');
  await page.capture("workspace-mobile");
  await page.click("#menu-toggle");
  assert.equal(await page.evaluate('document.querySelector("#menu-toggle").getAttribute("aria-expanded")'), "true");
  await page.key("Tab", 9);
  await page.key("Escape", 27);
  assert.equal(await page.evaluate("document.activeElement.id"), "menu-toggle");
  assert.equal(await page.evaluate('document.querySelector("#menu-toggle").getAttribute("aria-expanded")'), "false");
  await page.click("#menu-toggle");
  await page.click('.nav a[href="#notices"]');
  await page.heading("Recruitment notifications");
  assert.equal(await page.evaluate('document.querySelector("#menu-toggle").getAttribute("aria-expanded")'), "false");
  check("six pages at 768px and 360px, and mobile menu");
  await page.viewport(1440, 960);
  const contrast = await page.evaluate(`(() => {
    const selectors = ['.nav a[aria-current="page"]', '.demo-chip', '.badge.open'];
    const luminance = (value) => {
      const channels = value.match(/[\\d.]+/g).slice(0, 3).map((channel) => {
        const relative = Number(channel) / 255;
        return relative <= 0.04045 ? relative / 12.92 : ((relative + 0.055) / 1.055) ** 2.4;
      });
      return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
    };
    return selectors.map((selector) => {
      const style = getComputedStyle(document.querySelector(selector));
      const levels = [luminance(style.color), luminance(style.backgroundColor)].sort((a,b) => b-a);
      return (levels[0]+0.05)/(levels[1]+0.05);
    });
  })()`);
  assert.ok(contrast.every((ratio) => ratio >= 4.5), "Selected text and status badges meet 4.5:1");
  check("measured text contrast on navigation and status badges");
  assert.deepEqual(page.failures, [], "No uncaught frontend exceptions");
  assert.ok([...page.requests].every((url) => url.startsWith(base.origin + "/")), "Only loopback asset and API requests");
  check("no external requests or uncaught browser exceptions");
  const version = await page.command("Browser.getVersion");
  console.log(JSON.stringify({browser: version.product, passed: checks}, null, 2));
} finally {
  socket?.close();
  const exiting = chrome.exitCode === null && once(chrome, "exit");
  if (exiting) {
    chrome.kill();
    await Promise.race([exiting, pause(2_000)]);
  }
  await rm(profile, {recursive: true, force: true, maxRetries: 5, retryDelay: 150});
}
