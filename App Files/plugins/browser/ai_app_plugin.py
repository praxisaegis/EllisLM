"""Browser plugin for AI App: the AI drives its own visible Edge window that the user can watch.

Pages are summarized as readable text plus numbered interactive elements ([12] button "Sign in"),
which is far cheaper in tokens than raw HTML. Search uses DuckDuckGo.
"""
import json, time, urllib.parse
from browser_core import B
import browser_panel

def _t(name, desc, props=None, req=None):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": req or []}}}

S = {"type": "string"}
TOOLS = [
    _t("goto", "Open a URL in your own browser window (the user can watch it). Returns the page summary.", {"url": S}, ["url"]),
    _t("search", "Search the web with DuckDuckGo in the browser. Returns the results page summary.", {"query": S}, ["query"]),
    _t("look", "Summarize the current page: title, URL, readable text (from an offset), and numbered clickable elements/fields.",
       {"offset": {"type": "integer", "description": "text offset for long pages (default 0)"}}),
    _t("click", "Click element [n] from the latest page summary.", {"n": {"type": "integer"}}, ["n"]),
    _t("type", "Type text into field [n]. Set submit=true to press Enter after.",
       {"n": {"type": "integer"}, "text": S, "submit": {"type": "boolean"}}, ["n", "text"]),
    _t("key", "Press a key on the page, e.g. Enter, Escape, PageDown, Tab.", {"key": S}, ["key"]),
    _t("scroll", "Scroll the page down (or up with up=true).", {"up": {"type": "boolean"}}),
    _t("back", "Go back to the previous page."),
    _t("screenshot", "Take a screenshot of the browser and look at it (use when the text summary isn't enough)."),
    _t("js", "Run JavaScript in the page (body of an async function; return a small JSON-able value).", {"code": S}, ["code"]),
]

SNAP_JS = r"""(offset) => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
  document.querySelectorAll('[data-ai-ref]').forEach(e => e.removeAttribute('data-ai-ref'));
  const sel = 'a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[contenteditable=true],summary';
  const els = [...document.querySelectorAll(sel)].filter(vis).slice(0, 80);
  const lines = els.map((e, i) => {
    e.setAttribute('data-ai-ref', i + 1);
    const tag = e.tagName.toLowerCase(), type = e.getAttribute('type') || e.getAttribute('role') || '';
    let label = e.type==='password' ? 'Password' : (e.innerText || e.value || e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.getAttribute('title') || e.getAttribute('name') || '').trim().replace(/\s+/g, ' ').slice(0, 70);
    const href = tag === 'a' ? ' -> ' + (e.getAttribute('href') || '').slice(0, 60) : '';
    return `[${i + 1}] ${tag}${type ? ' ' + type : ''} "${label}"${href}`;
  });
  const main = document.querySelector('main,[role=main],#links,.results,#search,article') || document.body;
  const clone = main ? main.cloneNode(true) : null;
  if (clone) clone.querySelectorAll('select,option,script,style,noscript,svg,nav,footer,[aria-hidden=true]').forEach(n => n.remove());
  const text = (clone ? (clone.innerText || clone.textContent) : '').replace(/[ \t]+/g, ' ').replace(/\n\s*\n\s*\n+/g, '\n\n').trim();
  return { title: document.title, url: location.href, text: text.slice(offset, offset + 3500),
           more: Math.max(0, text.length - offset - 3500), elements: lines.join('\n') };
}"""

def _summary(offset=0):
    p = B.ensure()
    try:
        p.wait_for_load_state("domcontentloaded", timeout=8000)
    except Exception:
        pass
    time.sleep(0.6)
    s = p.evaluate(SNAP_JS, offset)
    out = f"PAGE: {s['title']}\nURL: {s['url']}\n\nTEXT:\n{s['text']}"
    if s["more"]:
        out += f"\n... ({s['more']} more chars; use look with offset={offset + 3500})"
    out += f"\n\nELEMENTS:\n{s['elements'] or '(none)'}"
    return out

def _el(n):
    return B.page.locator(f'[data-ai-ref="{int(n)}"]').first

def run(name, args):
    try:
        dock = browser_panel.panel
        if dock and not dock.failed:
            return dock.tool(name,args,SNAP_JS)
        if name == "goto":
            def f():
                url = args["url"].strip()
                if not url.startswith(("http://", "https://")):
                    url = "https://" + url
                if dock and not browser_panel.valid(url,dock.port):
                    raise ValueError("Address blocked")
                B.ensure().goto(url, wait_until="domcontentloaded", timeout=45000)
                return _summary()
            return B.call(f)
        if name == "search":
            def f():
                B.ensure().goto("https://duckduckgo.com/html/?q=" + urllib.parse.quote(args["query"]), wait_until="domcontentloaded", timeout=45000)
                return _summary()
            return B.call(f)
        if name == "look":
            return B.call(lambda: _summary(int(args.get("offset") or 0)))
        if name == "click":
            def f():
                B.ensure(); _el(args["n"]).click(timeout=8000)
                time.sleep(1.0)
                return _summary()
            return B.call(f)
        if name == "type":
            def f():
                B.ensure(); e = _el(args["n"]); e.fill(args.get("text", ""), timeout=8000)
                if args.get("submit"):
                    e.press("Enter"); time.sleep(1.2)
                return _summary()
            return B.call(f)
        if name == "key":
            def f():
                B.ensure().keyboard.press(args.get("key", "Enter")); time.sleep(0.8)
                return _summary()
            return B.call(f)
        if name == "scroll":
            def f():
                B.ensure().mouse.wheel(0, -800 if args.get("up") else 800); time.sleep(0.6)
                return _summary()
            return B.call(f)
        if name == "back":
            def f():
                B.ensure().go_back(wait_until="domcontentloaded", timeout=20000)
                return _summary()
            return B.call(f)
        if name == "screenshot":
            def f():
                B.ensure()
                return {"text": f"Screenshot of {B.page.url} attached.", "image": B.screenshot_b64()}
            return B.call(f)
        if name == "js":
            def f():
                return B.ensure().evaluate("async () => { try { return {ok: true, result: await (async () => { " + args.get("code", "") +
                                           " })()}; } catch (e) { return {ok: false, error: String(e && e.message || e)}; } }")
            return json.dumps(B.call(f), default=str)[:6000]
        return f"(unknown tool {name})"
    except Exception as e:
        return f"(browser error: {str(e)[:400]})"
