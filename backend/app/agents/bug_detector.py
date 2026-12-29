import time
from datetime import UTC, datetime
from urllib.parse import urlsplit


def classify(status, ms):
    issues = []
    if status >= 400:
        issues.append(("Critical" if status >= 500 else "High", f"HTTP {status}"))
    if ms > 3000:
        issues.append(("Medium", "Slow endpoint"))
    return issues


class Detector:
    def __init__(self, page, result, view):
        self.result = result
        self.view = view
        self.start = time.monotonic()
        self.pending = {}
        page.on("request", self.request)
        page.on("requestfinished", self.finished)
        page.on(
            "requestfailed",
            lambda r: self.issue("High", "Request failed", urlsplit(r.url).path),
        )
        page.on("pageerror", lambda e: self.issue("High", "Uncaught exception", str(e)))
        page.on(
            "console",
            lambda m: (
                self.issue("Medium", "Console error", m.text)
                if m.type == "error"
                else None
            ),
        )

    def issue(self, severity, kind, detail):
        issues = self.result["issues"]
        item = {
            "view": self.view,
            "severity": severity,
            "kind": kind,
            "detail": detail[:300],
        }
        if item not in issues and len(issues) < 100:
            issues.append(item)

    def request(self, r):
        self.pending[r] = time.monotonic()

    async def finished(self, r):
        start = self.pending.pop(r, self.start)
        ms = round((time.monotonic() - start) * 1000)
        response = await r.response()
        if not response:
            return
        url = urlsplit(r.url)._replace(query="", fragment="").geturl()[:400]
        if len(self.result["network"]) < 200:
            self.result["network"].append(
                {
                    "started": datetime.fromtimestamp(
                        time.time() - ms / 1000, UTC
                    ).isoformat(),
                    "view": self.view,
                    "url": url,
                    "method": r.method,
                    "status": response.status,
                    "ms": ms,
                    "offset": round((start - self.start) * 1000),
                }
            )
        for severity, kind in classify(response.status, ms):
            self.issue(severity, kind, url)

    async def inspect(self, page):
        for kind, detail in await page.evaluate("""() => {
          const findings=[];
          if(Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1) findings.push(['Horizontal overflow',Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)+'px']);
          for(const i of document.images) if(i.complete && !i.naturalWidth) findings.push(['Broken image',i.alt||i.src.split('?')[0]]);
          const nodes=[...document.querySelectorAll('button,a,input,select,[role=button]')].slice(0,100);
          for(const a of nodes){
            const r=a.getBoundingClientRect();
            if(!r.width||!r.height)continue;
            const b=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
            if(b&&!a.contains(b)&&!b.contains(a)) findings.push(['Obscured control',a.innerText||a.tagName]);
          }
          return findings.slice(0,30)
        }"""):
            self.issue("Medium", kind, detail)
