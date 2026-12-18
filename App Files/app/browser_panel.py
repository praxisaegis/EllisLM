"""Private WebView2 controls over the desktop chat. Only the chat owns the bridge."""
import json
import os
import threading
import time
import urllib.parse
import webbrowser

panel = None


def attach(win, root, port):
    global panel
    panel = Panel(win, os.path.join(root, 'browser-panel'), port)


def valid(url, port):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.scheme in ('http', 'https') and bool(u.hostname) and not u.username
                and not u.password and (u.port or (443 if u.scheme=='https' else 80)) != port
                and '\\' not in url and not any(ord(x)<32 for x in url))
    except (ValueError, TypeError):
        return False


class Tab:
    def __init__(self, number):
        self.id = number
        self.view = self.core = None
        self.url = self.error = self.icon = ''
        self.loading = self.suspended = False
        self.ready = threading.Event()
        self.nav = None


class Panel:
    def __init__(self, win, profile, port):
        self.win, self.profile, self.port = win, profile, port
        self.tabs = []
        self.serial = 0
        self.layout_seq = 0
        self.active = self.job = self.rect = None
        self.open = self.failed = self.closed = False
        self.lock = threading.Lock()
        self.cancel = threading.Event()

    def ui(self, fn, timeout=6):
        from System import Action
        event, result = threading.Event(), {}
        def invoke():
            try:
                if self.closed:
                    raise RuntimeError('Browser closed')
                if not event.is_set():
                    result['value'] = fn()
            except Exception as exc:
                result['error'] = exc
            finally:
                event.set()
        if self.closed or not self.win.native:
            raise RuntimeError('Browser closed')
        self.win.native.BeginInvoke(Action(invoke))
        if not event.wait(timeout):
            event.set()
            raise TimeoutError('Browser UI timed out')
        if 'error' in result:
            raise result['error']
        return result.get('value')

    def publish(self):
        if self.closed:
            return
        rows = []
        for t in self.tabs:
            c = t.core
            rows.append(dict(id=t.id, url=t.url, title=c.DocumentTitle if c else '',
                             icon=t.icon, error=t.error, busy=t.loading, back=bool(c and c.CanGoBack),
                             forward=bool(c and c.CanGoForward)))
        data = dict(tabs=rows, active=self.active.id if self.active else None,
                    job=self.job.id if self.job else None, open=self.open, failed=self.failed)
        self.win.native.webview.ExecuteScriptAsync('window.ellisTabs?.('+json.dumps(data)+')')

    def position(self):
        from System.Drawing import Rectangle
        size = self.win.native.ClientSize
        for tab in self.tabs:
            v = tab.view
            if not v:
                continue
            show = bool(self.open and self.rect and self.active is tab and tab.url and not tab.error)
            if show:
                x,y,w,h = self.rect
                v.Bounds = Rectangle(round(x*size.Width),round(y*size.Height),
                                     round(w*size.Width),round(h*size.Height))
                if tab.core and tab.suspended:
                    tab.core.Resume()
                    tab.suspended = False
                if not v.Visible:
                    v.Visible = True
                    v.BringToFront()
            elif v.Visible:
                v.Visible = False
            if tab.core and not tab.suspended and (not self.open or self.active is not tab) and not tab.loading:
                try:
                    tab.core.TrySuspendAsync()
                    tab.suspended = True
                except Exception:
                    pass

    def create(self):
        if len(self.tabs)>=8:
            raise ValueError('Eight tabs open. Close one first.')
        self.serial += 1
        t = Tab(self.serial)
        self.tabs.append(t)
        self.active = t
        self.open = True
        return t

    def init(self, t):
        from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties
        from System.Drawing import Color
        if t.view:
            return
        v = t.view = WebView2()
        p = CoreWebView2CreationProperties()
        p.UserDataFolder = self.profile
        p.set_IsInPrivateModeEnabled(False)
        v.CreationProperties = p
        v.DefaultBackgroundColor = Color.FromArgb(25,24,24)
        v.Visible = False
        self.win.native.Controls.Add(v)
        def ready(sender, event):
            if self.closed or t not in self.tabs:
                return
            try:
                if not event.IsSuccess:
                    raise RuntimeError(str(event.InitializationException))
                self.bind(t, v.CoreWebView2)
                if t.url:
                    t.core.Navigate(t.url)
            except Exception as exc:
                self.failed = True
                t.error = 'Browser unavailable. '+str(exc)[:140]
                t.loading = False
            finally:
                t.ready.set()
                self.position()
                self.publish()
        v.CoreWebView2InitializationCompleted += ready
        v.EnsureCoreWebView2Async(None)

    def bind(self,t,c):
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState as Permission, CoreWebView2WebResourceContext as Context
        from System import Action, Uri
        from System.Windows.Forms import MessageBox, MessageBoxButtons, DialogResult
        s = c.Settings
        s.IsWebMessageEnabled = False
        s.AreHostObjectsAllowed = False
        s.AreDevToolsEnabled = False
        s.IsPasswordAutosaveEnabled = False
        s.IsGeneralAutofillEnabled = False

        def alive():
            return not self.closed and t in self.tabs

        def start(_,e):
            if not alive() or not valid(e.Uri,self.port):
                e.Cancel = True
                if alive():
                    t.error = 'Address blocked'
                    t.loading = False
                    self.position()
                    self.publish()
                return
            t.nav = e.NavigationId
            t.url,t.loading,t.error,t.icon = e.Uri,True,'',''
            self.position()
            self.publish()

        def frame(_,e):
            if not valid(e.Uri,self.port):
                e.Cancel = True

        def resource(_,e):
            if not valid(e.Request.Uri,self.port):
                e.Response = c.Environment.CreateWebResourceResponse(None,403,'Blocked','')

        def finish(_,e):
            if not alive() or t.nav!=e.NavigationId:
                return
            t.loading = False
            if not e.IsSuccess and str(e.WebErrorStatus)!='OperationCanceled':
                t.error = 'Couldn’t load this page · '+str(e.WebErrorStatus)
            self.position()
            self.publish()

        def changed(*_):
            if alive():
                if valid(c.Source,self.port) and not t.loading:
                    t.url = c.Source
                self.publish()

        def favicon(*_):
            if not alive():
                return
            from Microsoft.Web.WebView2.Core import CoreWebView2FaviconImageFormat
            from System.IO import MemoryStream
            from System import Convert
            try:
                task = c.GetFaviconAsync(CoreWebView2FaviconImageFormat.Png)
                nav = t.nav
                def fetch():
                    try:
                        stream = self.wait(task,5)
                        buf = MemoryStream()
                        stream.CopyTo(buf)
                        if buf.Length>100000 or not buf.Length:
                            return
                        data = 'data:image/png;base64,'+Convert.ToBase64String(buf.ToArray())
                        def set_icon():
                            if alive() and t.nav==nav:
                                t.icon = data
                                self.publish()
                        self.ui(set_icon)
                    except Exception:
                        pass
                threading.Thread(target=fetch,daemon=True).start()
            except Exception:
                pass

        def popup(_,e):
            e.Handled=True
            if alive() and self.active is t and valid(e.Uri,self.port):
                if len(self.tabs)<8:
                    self.navigate(self.create(),e.Uri)
                else:
                    self.notify('Eight tabs open. Close one first.')

        def ask(e, question, answer):
            hold = e.GetDeferral()
            def show():
                try:
                    ok = alive() and self.open and self.active is t and MessageBox.Show(
                        self.win.native,question,'EllisLM browser',MessageBoxButtons.YesNo)==DialogResult.Yes
                    answer(ok)
                finally:
                    hold.Complete()
            self.win.native.BeginInvoke(Action(show))

        def permission(_,e):
            e.State=Permission.Deny
            if hasattr(e,'SavesInProfile'):
                e.SavesInProfile=False
            if e.IsUserInitiated and valid(e.Uri,self.port):
                ask(e,'Allow '+Uri(e.Uri).Host+' to use '+str(e.PermissionKind)+'?',
                    lambda ok:setattr(e,'State',Permission.Allow if ok else Permission.Deny))

        def download(_,e):
            e.Cancel=True
            if valid(e.DownloadOperation.Uri,self.port):
                ask(e,'Download '+os.path.basename(e.ResultFilePath)+' from '+Uri(e.DownloadOperation.Uri).Host+'?',
                    lambda ok:setattr(e,'Cancel',not ok))

        c.NavigationStarting += start
        c.FrameNavigationStarting += frame
        c.AddWebResourceRequestedFilter('*',getattr(Context,'All'))
        c.WebResourceRequested += resource
        c.NavigationCompleted += finish
        c.SourceChanged += changed
        c.DocumentTitleChanged += changed
        c.HistoryChanged += changed
        c.NewWindowRequested += popup
        c.PermissionRequested += permission
        c.DownloadStarting += download
        if hasattr(c,'FaviconChanged'):
            c.FaviconChanged += favicon
        t.core = c

    def notify(self,text):
        self.win.native.webview.ExecuteScriptAsync('window.ellisNotice?.('+json.dumps(text)+')')

    def navigate(self,t,url):
        if not valid(url,self.port):
            raise ValueError('Only web addresses outside EllisLM can open here.')
        t.url,t.loading,t.error = url,True,''
        if t.core:
            t.core.Navigate(url)
        elif not t.view:
            try:
                self.init(t)
            except Exception:
                t.error = 'Browser unavailable. Open Browser again to use Edge.'
                self.failed = True
                t.ready.set()
                t.loading = False
        self.position()
        self.publish()

    def stop(self):
        self.cancel.set()
        if self.job and self.job.core:
            self.job.core.Stop()
            self.job.core.CallDevToolsProtocolMethodAsync('Runtime.terminateExecution','{}')
            self.job.loading=False
        self.job=None

    def command(self,action,value=None):
        if action=='layout':
            if value['seq'] < self.layout_seq:
                return
            self.layout_seq=value['seq']
            self.rect=value['rect']
            self.position()
            return
        t=self.active
        if action in ('select','remove'):
            t=next((x for x in self.tabs if x.id==value),None)
            if not t:
                return
        if action=='close':
            self.stop()
            self.open=False
            self.rect=None
        elif action=='remove':
            if self.job is t:
                self.stop()
            i=self.tabs.index(t)
            self.tabs.remove(t)
            if t.view:
                t.view.Dispose()
            if self.active is t:
                self.active=self.tabs[min(i,len(self.tabs)-1)] if self.tabs else None
            if not self.tabs:
                self.open=False
        elif action=='select':
            self.active=t
        elif action in ('new','open','link'):
            self.open=True
            if not t or action=='new' or (action=='link' and t.url):
                t=self.create()
            if value:
                self.navigate(t,value)
        elif action=='stopAI':
            self.stop()
        elif action=='clear':
            if not t:
                return
            if not t.view:
                self.init(t)
            return t
        elif t:
            if action=='go':
                self.navigate(t,value)
            elif action=='external' and valid(t.url,self.port):
                threading.Thread(target=webbrowser.open,args=(t.url,),daemon=True).start()
            elif t.core:
                if action=='back' and t.core.CanGoBack:
                    t.core.GoBack()
                elif action=='forward' and t.core.CanGoForward:
                    t.core.GoForward()
                elif action=='refresh':
                    self.navigate(t,t.url) if t.error else t.core.Reload()
                elif action=='stop':
                    t.core.Stop()
                    t.loading=False
        self.position()
        self.publish()

    def request(self,action,value):
        try:
            result=self.ui(lambda:self.command(action,value))
            if action=='clear' and result:
                if not result.ready.wait(10):
                    raise TimeoutError('Could not clear data')
                self.wait(self.ui(lambda:result.core.Profile.ClearBrowsingDataAsync()),30)
                def reset():
                    for tab in list(self.tabs):
                        self.command('remove',tab.id)
                    self.command('new')
                self.ui(reset)
            return {'ok':True}
        except Exception as e:
            return {'error':str(e)[:180]}

    def shutdown(self):
        self.closed=True
        self.cancel.set()
        for t in self.tabs:
            t.ready.set()

    def wait(self,task,seconds,cancel=None):
        deadline=time.monotonic()+seconds
        while not task.IsCompleted:
            if self.closed or cancel and cancel.is_set():
                raise InterruptedError('Stopped')
            if time.monotonic()>deadline:
                raise TimeoutError('Browser timed out')
            time.sleep(.025)
        if task.IsFaulted:
            raise RuntimeError(str(task.Exception)[:300])
        return getattr(task,'Result',None)


    def tool(self,name,args,snap):
        with self.lock:
            cancel=threading.Event()
            def begin():
                self.open=True
                t=self.active or self.create()
                self.job=t
                self.cancel=cancel
                self.position()
                self.publish()
                return t
            t=self.ui(begin)
            def check():
                if cancel.is_set() or self.closed or self.job is not t:
                    raise InterruptedError('Stopped')
            def run(fn):
                def guarded():
                    check()
                    return fn()
                return self.ui(guarded)
            def pause(seconds):
                cancel.wait(seconds)
                check()
            def settled():
                pause(.32)
                deadline=time.monotonic()+35
                while t.loading or not t.ready.is_set():
                    if time.monotonic()>deadline:
                        raise TimeoutError('Page load timed out')
                    pause(.08)
                if t.error:
                    raise ValueError(t.error)
                pause(.25)
            def js(code):
                task=run(lambda:t.core.ExecuteScriptAsync(code))
                return json.loads(self.wait(task,10,cancel))
            def cdp(method,**params):
                task=run(lambda:t.core.CallDevToolsProtocolMethodAsync(method,json.dumps(params)))
                return json.loads(self.wait(task,12,cancel))
            def key(key):
                codes={'Enter':13,'Escape':27,'Tab':9,'ArrowUp':38,'ArrowDown':40,'ArrowLeft':37,
                       'ArrowRight':39,'PageUp':33,'PageDown':34,'Backspace':8,'Delete':46,'Home':36,'End':35,'Space':32}
                code=codes.get(key,ord(key.upper()) if len(key)==1 and key.isascii() else None)
                if not code:
                    raise ValueError('Unsupported key')
                for event in ('keyDown','keyUp'):
                    cdp('Input.dispatchKeyEvent',type=event,key=key,windowsVirtualKeyCode=code,
                        text=('\r' if key=='Enter' else ' ' if key=='Space' else key if len(key)==1 else '') if event=='keyDown' else '')
            try:
                if name in ('goto','search'):
                    url=('https://duckduckgo.com/html/?q='+urllib.parse.quote(args['query']) if name=='search' else args['url'].strip())
                    if '://' not in url:
                        url='https://'+url
                    run(lambda:self.navigate(t,url))
                elif not t.url:
                    return 'New tab. Use search or goto first.'
                settled()
                if name=='screenshot':
                    return {'text':'Screenshot of '+t.url,'image':cdp('Page.captureScreenshot',format='jpeg',quality=72)['data']}
                if name=='js':
                    expr='(async()=>{try{return {ok:true,result:await (async()=>{'+args['code']+'\n})()}}catch(e){return {ok:false,error:String(e)}}})()'
                    data=cdp('Runtime.evaluate',expression=expr,awaitPromise=True,returnByValue=True)
                    return json.dumps(data['result'].get('value'))[:6000]
                if name in ('click','type'):
                    ref=int(args['n'])
                    loc=js("""(()=>{let e=document.querySelector('[data-ai-ref="%d"]');
                        if(!e)return null;
                        if(e.type==='password') return 'password';
                        e.scrollIntoView({block:'center',behavior:'instant'});
                        const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
                        if(!e.contains(document.elementFromPoint(x,y)))return null;
                        return {x,y}})()"""%ref)
                    if loc=='password':
                        return 'Ask the user to enter the password in the browser.'
                    if not loc:
                        raise ValueError('Element unavailable. Use look again.')
                    for event in ('mousePressed','mouseReleased'):
                        cdp('Input.dispatchMouseEvent',type=event,button='left',clickCount=1,**loc)
                    if name=='type':
                        if not js("""(()=>{let e=document.activeElement;
                            if(!e.matches('[data-ai-ref="%d"]')||e.type==='password')return false;
                            if(e.isContentEditable)document.execCommand('selectAll');
                            else if(e.select)e.select();else return false;
                            return true})()"""%ref):
                            raise ValueError('Field is not editable')
                        cdp('Input.insertText',text=str(args.get('text','')))
                        if args.get('submit'):
                            key('Enter')
                elif name=='scroll':
                    js('window.scrollBy(0,'+('-800' if args.get('up') else '800')+')')
                elif name=='back':
                    run(lambda:t.core.GoBack() if t.core.CanGoBack else None)
                elif name=='key':
                    key(args.get('key','Enter'))
                if name not in ('look','search','goto'):
                    settled()
                offset=max(0,int(args.get('offset',0)))
                data=js('('+snap+')('+str(offset)+')')
                if not data:
                    raise RuntimeError('Page unavailable')
                text="PAGE: {title}\nURL: {url}\n\nTEXT:\n{text}".format(**data)
                if data['more']:
                    text+=f"\n... ({data['more']} more chars; use look with offset={offset+3500})"
                return text+'\n\nELEMENTS:\n'+(data['elements'] or '(none)')
            finally:
                def finish():
                    if self.job is t:
                        self.job=None
                        self.publish()
                if not self.closed:
                    self.ui(finish)

