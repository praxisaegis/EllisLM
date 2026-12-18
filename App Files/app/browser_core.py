"""Shared visible browser for AI App plugins (browser + onshape).

One Edge window with its own saved profile (App Files\\browser-profile), so the user can watch the AI work
and signs into sites (e.g. Onshape) once. All Playwright calls run on one worker thread.
"""
import base64, os, queue, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # ...\App Files
PROFILE = os.path.join(ROOT, "browser-profile")


class Browser:
    def __init__(self):
        self.q = queue.Queue()
        self.pw = self.ctx = self.page = None
        self.last = 0.0
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            fn, box, done = self.q.get()
            try:
                box["r"] = fn()
            except Exception as e:
                box["e"] = e
            done.set()

    def call(self, fn, timeout=180):
        """Run fn on the browser thread and return its result."""
        box, done = {}, threading.Event()
        self.q.put((fn, box, done))
        if not done.wait(timeout):
            raise RuntimeError("browser timed out")
        if "e" in box:
            raise box["e"]
        return box["r"]

    # ---- everything below runs on the browser thread ----
    def ensure(self):
        try:
            if self.page is not None and not self.page.is_closed():
                return self.page
        except Exception:
            pass
        if self.ctx is not None:
            try:  # window closed but browser alive: use another open tab or a new one
                pages = [p for p in self.ctx.pages if not p.is_closed()]
                if pages:
                    self.page = pages[-1]
                    return self.page
                self.page = self.ctx.new_page()
                return self.page
            except Exception:
                self.ctx = None
        if self.pw is None:
            from playwright.sync_api import sync_playwright
            self.pw = sync_playwright().start()
        self.ctx = self.pw.chromium.launch_persistent_context(
            PROFILE, channel="msedge" if os.name == "nt" else None, headless=False, no_viewport=True,
            args=["--start-maximized", "--disable-features=Translate"])
        self.ctx.on("page", self._new_tab)       # follow links that open new tabs
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self.page

    def _new_tab(self, p):
        self.page = p

    def screenshot_b64(self):
        png = self.page.screenshot(type="jpeg", quality=70, full_page=False)
        return base64.b64encode(png).decode()


B = Browser()
