from playwright.sync_api import sync_playwright
import pathlib, sys, threading, http.server, functools, re
root=pathlib.Path('site').resolve()
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',8765),functools.partial(H,directory=str(root))); threading.Thread(target=srv.serve_forever,daemon=True).start()
pages=['']+sorted(str(p.parent.relative_to(root))+'/' for p in root.rglob('index.html') if p.parent!=root)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    seen=set()
    for n,w,h in(('d',1280,800),('m',390,844)):
        c=b.new_context(viewport={'width':w,'height':h}); c.route(re.compile('google|gstatic'),lambda r:r.abort())
        for u in pages:
            g=c.new_page(); er=[]; g.on('pageerror',lambda e:er.append(str(e)))
            g.goto('http://127.0.0.1:8765/'+u,wait_until='load'); g.wait_for_timeout(700)
            g.evaluate("document.querySelectorAll('[data-seen]').forEach(e=>e.classList.add('seen'))"); g.wait_for_timeout(700)
            g.screenshot(path=f"/tmp/s_{n}_{u.strip('/').replace('/','-') or 'home'}.png",full_page=True)
            print(n,u or '/','H',g.evaluate('document.documentElement.scrollHeight'),'over',g.evaluate('document.documentElement.scrollWidth-innerWidth'),er or '')
            if n=='d':
                for l in g.evaluate("[...document.querySelectorAll('a[href]')].map(a=>a.href)"):
                    if '8765' in l: seen.add(l)
            g.close()
    c=b.new_context(); g=c.new_page()
    for l in sorted(seen):
        base,_,f=l.partition('#'); r=g.request.get(base)
        if r.status!=200: print('BAD',l,r.status)
        elif f and "/groups/" in base and not f.startswith("cold"):
            g.goto('about:blank'); g.goto(l,wait_until='load')
            if not g.evaluate('!!document.querySelector(".hc.open,.wk[open]")'): print('NOOPEN',l)
    print('links',len(seen)); b.close()
