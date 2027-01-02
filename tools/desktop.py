"""DoomPascal desktop UI. Only the Tk thread owns widgets and opens the browser."""
import ctypes
import os
import subprocess
import lab_runtime as lab
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import issue_report as reports
import report_files
import build_catalog as builds

BG='#222324'
BAR='#1c1d1e'
FG='#f3f3f3'
SUB='#c2c3c4'
EDGE='#474849'
BOX='#191a1b'
RED='#cc4128'

class Window:
    def __init__(self,root,app):
        self.root=root
        self.api=app
        self.t=app.text
        self.p=app.pascal
        self.version=self.p.gpucheck.VERSION
        self.probe=self.p.HOME/'evidence'/self.p.gpucheck.REPORT
        self.events=queue.Queue()
        self.busy=False
        self.activity=None
        self.last=reports.previous(self.p.HOME,self.version)
        self.stage=None
        self.gpu={}
        self.cpu_check=None
        self.selection=(None,None)
        self.mode=tk.IntVar(value=3 if lab.POLARIS else 1)
        self.mode.trace_add('write',lambda *_:self.describe())
        self.scale=root.winfo_fpixels('1i')/96
        root.title('DoomPascal · '+lab.TITLE)
        root.configure(bg=BG)
        root.resizable(False,False)
        root.option_add('*Font','{Segoe UI} 10')
        root.option_add('*Label.background',BG)
        root.option_add('*Label.foreground',FG)
        root.option_add('*Frame.background',BG)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.launch=tk.Frame(root)
        self.launch.pack(fill='both',expand=True)
        self.diagnostic=tk.Frame(root)
        self.versions=tk.Frame(root)
        self.page=self.launch
        self.catalog=builds.Catalog(self.p.HOME,self.version)
        self.refreshing=False
        self.main_panel()
        self.report_panel()
        self.versions_panel()
        root.bind('<Return>',self.enter)
        root.bind('<Escape>',lambda e:self.back() if self.page!=self.launch else None)
        for k in lab.modes(self.t):
            root.bind(str(k),lambda e,k=k:self.mode.set(k) if self.page==self.launch and not self.busy else None)
        root.update_idletasks()
        w=max(self.px(600),self.launch.winfo_reqwidth())
        root.geometry(f'{w}x{self.launch.winfo_reqheight()}+{max(0,(root.winfo_screenwidth()-w)//2)}+{max(0,(root.winfo_screenheight()-self.px(540))//2)}')
        if os.name=='nt':
            try:
                handle=ctypes.windll.user32.GetParent(root.winfo_id())
                ctypes.windll.dwmapi.DwmSetWindowAttribute(handle,20,ctypes.byref(ctypes.c_int(1)),4)
                icon=Path(self.p.ROOT)/'doompascal.ico'
                if icon.exists():root.iconbitmap(str(icon))
            except (OSError,AttributeError,tk.TclError):pass
        self.update_versions()
        if self.catalog.automatic():self.refresh()
        else:self.idle_message()
        self.before_probe=reports.stamp(self.probe)
        self.begin('probe',self.discover)
        root.after(75,self.poll)

    def px(self,x):return round(self.scale*x)

    def button(self,parent,text,command,primary=False):
        b=tk.Button(parent,text=text,command=command,bg=RED if primary else '#353637',
            fg=FG,activebackground='#e24d32' if primary else '#464748',activeforeground='white',
            disabledforeground='#aeaeae',font=('Segoe UI',10,'bold' if primary else 'normal'),
            padx=self.px(24 if primary else 13),pady=self.px(5),relief='flat',bd=1,cursor='hand2')
        return b

    def panel(self,frame):
        bar=tk.Frame(frame,bg=BAR,padx=self.px(22),pady=self.px(14))
        bar.pack(fill='x',side='bottom')
        tk.Frame(frame,height=1,bg=EDGE).pack(side='bottom',fill='x')
        panel=tk.Frame(frame,padx=self.px(22),pady=self.px(17))
        panel.pack(fill='both',expand=True)
        return panel,bar

    def main_panel(self):
        t=self.t
        body,bar=self.panel(self.launch)
        head=tk.Frame(body);head.pack(fill='x')
        tk.Label(head,text='DOOM: The Dark Ages',font=('Segoe UI',15,'bold')).pack(side='left')
        self.source=tk.Label(head,fg=SUB);self.source.pack(side='right')
        folder=tk.Frame(body);folder.pack(fill='x',pady=(self.px(10),self.px(5)))
        self.pick=self.button(folder,t('Browse…','Обзор…'),self.browse)
        self.pick.pack(side='right',padx=(self.px(8),0))
        self.path=tk.StringVar()
        self.pathbox=tk.Entry(folder,textvariable=self.path,state='readonly',readonlybackground=BOX,
            fg=FG,relief='flat',bd=self.px(6),font=('Segoe UI',9),width=30)
        self.pathbox.pack(fill='both',expand=True)
        row=tk.Frame(body);row.pack(fill='x')
        self.card=tk.Label(row,fg=SUB,text=t('Checking Vulkan…','Проверка Vulkan…'),font=('Segoe UI',9))
        self.card.pack(side='left')
        self.driver=tk.Label(row,fg=SUB,font=('Segoe UI',9));self.driver.pack(side='right')
        sep=tk.Frame(body);sep.pack(fill='x',pady=(self.px(18),self.px(6)))
        tk.Label(sep,text=t('Launch mode','Режим запуска'),font=('Segoe UI',10,'bold')).pack(side='left')
        tk.Frame(sep,height=1,bg=EDGE).pack(fill='x',expand=True,padx=(12,0))
        self.radios=[]
        for i,label in lab.modes(t).items():
            label=str(i)+'   '+label
            b=tk.Radiobutton(body,text=label,variable=self.mode,value=i,fg=FG,bg=BG,activebackground=BG,
                activeforeground='white',disabledforeground=SUB,selectcolor=RED,relief='flat',cursor='hand2',
                padx=self.px(7),pady=self.px(5),highlightthickness=0)
            b.pack(anchor='w')
            self.radios.append(b)
        if lab.CPU:
            row=tk.Frame(body);row.pack(fill='x',pady=(self.px(7),0))
            self.test_button=self.button(row,t('Run CPU test','Проверить CPU'),self.cpu_test)
            self.test_button.pack(side='left')
            self.radios.append(self.test_button)
            self.test_text=tk.Label(row,fg=SUB,font=('Segoe UI',9))
            self.test_text.pack(side='left',padx=self.px(10))
        self.status=tk.Label(body,fg=SUB,anchor='w',justify='left',wraplength=self.px(546),font=('Segoe UI',9))
        self.status.pack(fill='x',pady=(self.px(12),0))
        self.report_btn=self.button(bar,t('Report a problem…','Сообщить об ошибке…'),self.show_report)
        self.report_btn.pack(side='left')
        self.play=self.button(bar,t('▶  Play','▶  Играть'),self.run,True)
        self.play.pack(side='right')
        self.update_title=t('Versions & updates','Версии и обновления')
        self.update_btn=self.button(bar,self.update_title,self.show_versions)
        self.update_btn.pack(side='left',padx=self.px(8))

    def report_panel(self):
        t=self.t
        body,bar=self.panel(self.diagnostic)
        tk.Label(body,text=t('Report a problem','Сообщить об ошибке'),font=('Segoe UI',15,'bold')).pack(anchor='w')
        self.info=tk.Label(body,fg=SUB,font=('Segoe UI',9));self.info.pack(anchor='w',pady=(2,10))
        preview=tk.Frame(body);preview.pack(fill='both',expand=True)
        self.details=tk.Text(preview,wrap='word',font=('Consolas',10),height=11,width=45,
                      fg=FG,bg=BOX,bd=0,padx=10,pady=8,state='disabled')
        scroll=tk.Scrollbar(preview,command=self.details.yview)
        self.details.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        self.details.pack(fill='both',expand=True)
        self.help=tk.Label(body,fg=SUB,font=('Segoe UI',9),anchor='w',justify='left',wraplength=self.px(540),
            text=t('Both buttons save the report and show it in File Explorer. For an existing issue, choose “Save report”. Review the ZIP before dragging it into the issue.',
            'Обе кнопки сохраняют отчёт и показывают его в Проводнике. Если обращение уже есть, нажмите «Сохранить отчёт». Проверьте архив и перетащите его в поле комментария.'))
        self.help.pack(fill='x',pady=(self.px(12),0))
        self.button(bar,t('Back','Назад'),self.back).pack(side='left')
        self.save_btn=self.button(bar,t('Save report','Сохранить отчёт'),lambda:self.prepare_report(False))
        self.save_btn.pack(side='left',padx=self.px(8))
        self.prepare_btn=self.button(bar,t('Prepare report and open GitHub','Подготовить отчёт и открыть GitHub'),lambda:self.prepare_report(True),True)
        self.prepare_btn.pack(side='right')

    def switch(self,new):
        self.page.pack_forget()
        self.page=new
        new.pack(fill='both',expand=True)
        self.root.update_idletasks()
        self.root.geometry(f'{max(self.px(600),new.winfo_reqwidth())}x{new.winfo_reqheight()}')
        self.root.focus_set()

    def show_report(self):
        t=self.t
        if self.activity:
            self.data=self.activity.collect('in progress',self.gpu)
        elif self.last:
            self.data=self.last
        else:
            self.data=dict(self.gpu,version=self.version,**reports.hardware())
        self.data=self.data.copy()
        if self.cpu_check:self.data['cpu_test']=self.cpu_check
        self.visible=reports.summary(self.data)
        if 'lab_mode' in self.data and '_lab' not in self.data:
            self.visible+='\n'+t('No Lab data yet. Only basic diagnostics are available.',
                                  'Данных Lab пока нет. Доступна базовая диагностика.')
        self.info.config(text=t('Current session','Текущий запуск') if self.activity else
            t('Last launch','Последний запуск')+' · '+self.data['launched'] if self.last else t('System check','Проверка системы'))
        self.details.config(state='normal');self.details.delete('1.0','end')
        self.details.insert('1.0',self.visible);self.details.config(state='disabled')
        self.switch(self.diagnostic)

    def prepare_report(self,open_issue):
        # Refresh the snapshot on click, particularly during a black screen.
        if self.activity:
            self.show_report()
        try:
            path=report_files.store(self.p.HOME,reports.archive(self.data))
        except OSError as e:
            self.error(e)
            return
        if open_issue:
            try:os.startfile(reports.NEW)
            except OSError as e:self.error(e)
        try:report_files.reveal(path)
        except OSError:
            try:os.startfile(str(path.parent))
            except OSError:
                messagebox.showinfo('DoomPascal',self.t('Report saved','Отчёт сохранён')+'\n'+str(path),parent=self.root)

    def versions_panel(self):
        t=self.t
        body,bar=self.panel(self.versions)
        head=tk.Frame(body);head.pack(fill='x')
        tk.Label(head,text=self.update_title,font=('Segoe UI',15,'bold')).pack(side='left')
        tk.Label(head,text=lab.TITLE,fg=SUB).pack(side='right')
        self.series={
            'main':('DoomPascal',t('Main build for everyday use. Includes the AMD Lab 8 fix for supported RX 5000 cards.',
                'Основная сборка. Исправление из AMD Lab 8 для совместимых RX 5000 уже включено.')),
            'rx5000-amd-lab':('AMD Lab',t('Startup experiments for Radeon RX 5000. Try the main build first.',
                'Тесты запуска на Radeon RX 5000. Сначала попробуйте основную сборку.')),
            'amd-polaris-lab':('Polaris Lab',t('Experimental support for Radeon RX 470, 480, 570 and 580. Gameplay is unconfirmed.',
                'Для Radeon RX 470, 480, 570 и 580. Запуск игры на этих картах пока не подтверждён.')),
            'cpu-lab':('CPU Lab',t('For CPUs with AVX but no AVX2. Run the CPU self-test before playing.',
                'Для процессоров с AVX без AVX2. Перед игрой выполните проверку процессора из инструкции.')),
            'freeze-lab':('Freeze Lab',t('Collects diagnostics for freezes, including chapter transitions. Use it to investigate a hang.',
                'Диагностика зависаний во время игры и при переходе между главами. Помогает найти причину.'))}
        main=tk.Frame(body)
        main.pack(fill='x',pady=(self.px(16),self.px(13)))
        self.options={}
        nav=tk.Frame(main,bg=BOX,width=self.px(192),height=self.px(210))
        nav.pack(side='left',fill='y');nav.pack_propagate(False)
        for key in builds.SERIES:
            b=tk.Button(nav,anchor='w',font=('Segoe UI',10),fg=FG,activebackground=EDGE,
                activeforeground=FG,relief='flat',bd=0,padx=self.px(12),cursor='hand2',
                command=lambda k=key:self.select_build(k))
            b.pack(fill='both',expand=True)
            self.options[key]=b
        pane=tk.Frame(main);pane.pack(side='left',fill='both',expand=True,padx=(self.px(18),0))
        self.series_name=tk.Label(pane,font=('Segoe UI',12,'bold'),anchor='w')
        self.series_name.pack(fill='x')
        self.use=tk.Label(pane,anchor='nw',justify='left',wraplength=self.px(332),height=4,fg=SUB)
        self.use.pack(fill='x',pady=(self.px(3),self.px(4)))
        release=tk.Frame(pane);release.pack(fill='x')
        tk.Label(release,text=t('GitHub release','Версия на GitHub')).pack(side='left')
        self.choose=tk.Menubutton(release,bg=BOX,fg=FG,activebackground=EDGE,activeforeground=FG,
            padx=self.px(10),pady=self.px(5),relief='flat',cursor='hand2',anchor='w',width=11)
        self.dropdown=tk.Menu(self.choose,tearoff=False,bg=BOX,fg=FG,activebackground=RED,activeforeground=FG)
        self.choose.configure(menu=self.dropdown)
        self.choose.pack(side='right')
        self.watch=tk.BooleanVar()
        self.follow_btn=tk.Checkbutton(pane,text=t('Follow this series','Следить за обновлениями'),variable=self.watch,
            command=self.follow,selectcolor=RED,bg=BG,fg=FG,activebackground=BG,activeforeground=FG,
            cursor='hand2',highlightthickness=0)
        self.follow_btn.pack(anchor='w',pady=(self.px(10),0))
        self.tip=tk.Label(pane,fg='#ffc486',font=('Segoe UI',9),anchor='w')
        self.tip.pack(fill='x',pady=(self.px(3),0))
        tk.Frame(body,bg=EDGE,height=1).pack(fill='x')
        self.check_text=tk.Label(body,anchor='w',fg=SUB,font=('Segoe UI',9),
            text=t('Automatic checks are off.','Автоматическая проверка выключена.'))
        self.check_text.pack(fill='x',pady=(self.px(10),0))
        self.auto=tk.BooleanVar(value=not (self.p.HOME/builds.updates.DISABLED).exists())
        self.auto_btn=tk.Checkbutton(body,variable=self.auto,command=self.set_auto,selectcolor=RED,
            bg=BG,fg=FG,activebackground=BG,activeforeground=FG,cursor='hand2',highlightthickness=0,
            text=t('Check followed series at startup','Проверять выбранные серии при запуске'))
        self.auto_btn.pack(anchor='w',pady=(self.px(4),0))
        self.button(bar,t('Back','Назад'),self.back).pack(side='left')
        self.check_now=self.button(bar,t('Check now','Проверить сейчас'),self.refresh)
        self.check_now.pack(side='left',padx=self.px(8))
        self.open_build=self.button(bar,t('Open on GitHub ↗','Открыть на GitHub ↗'),self.release,True)
        self.open_build.pack(side='right')
        self.selected=lab.SERIES
        self.tag=None

    def show_versions(self):
        pending=self.catalog.pending()
        self.select_build(lab.SERIES if lab.SERIES in pending else pending[0] if pending else self.selected)
        self.switch(self.versions)

    def select_build(self,key):
        self.selected=key
        self.tag=None
        self.update_versions()

    def select_tag(self,tag):
        self.tag=tag
        label=tag[1:] if self.selected=='main' else tag.rsplit('-',1)[1]
        self.choose.config(text=label+'  ▾',state='normal')
        self.open_build.config(state='normal')

    def update_versions(self):
        key=self.selected
        t=self.t
        pending=self.catalog.pending()
        hint=builds.suggestions(self.gpu,ctypes.windll.kernel32.IsProcessorFeaturePresent(39))
        count=len(pending)
        self.update_btn.config(text=self.update_title+(f' ({count})' if count else ''),
                               fg='#ffc486' if count else FG)
        for k,b in self.options.items():
            tag=self.catalog.latest(k)
            number=tag[1:] if k=='main' and tag else tag.rsplit('-',1)[1] if tag else ''
            badge='  ●' if k in pending else '  ★' if k in hint else ''
            title=self.series[k][0]+('  '+number if 0<len(number)<=9 else '')
            b.config(text=title+badge,bg='#424344' if k==key else BOX,
                     fg='#ffc486' if k in pending else FG)
        self.series_name.config(text=self.series[key][0])
        self.use.config(text=self.series[key][1])
        self.watch.set(key in self.catalog.watching)
        tip=''
        if key in pending:tip=t('New release available','Есть обновление')
        elif key==lab.SERIES and self.catalog.latest(key):
            published=builds.identify(self.catalog.latest(key))[1]
            if self.catalog.installed>published:tip=t('This copy is newer than GitHub.','Локальная версия новее опубликованной.')
            if self.catalog.installed==published:tip=t('You have the latest version.','У вас последняя версия.')
        elif key!=lab.SERIES:tip=t('Separate download in your browser','Скачивается отдельно через браузер')
        self.tip.config(text=tip)
        tags=self.catalog.tags[key]
        self.dropdown.delete(0,'end')
        for tag in tags:
            label=tag[1:] if key=='main' else tag.rsplit('-',1)[1]
            self.dropdown.add_command(label=label,command=lambda tag=tag:self.select_tag(tag))
        if tags:
            self.select_tag(self.tag if self.tag in tags else tags[0])
        else:
            self.tag=None
            self.choose.config(state='disabled',text='—')
            self.open_build.config(state='disabled')

    def set_auto(self):
        try:builds.updates.set_enabled(self.p.HOME,self.auto.get())
        except OSError as e:
            self.auto.set(not self.auto.get())
            self.error(e)
            return
        if self.catalog.automatic():self.refresh()
        elif not self.refreshing:self.idle_message()

    def idle_message(self):
        t=self.t
        self.check_text.config(text=t('Automatic checks are off.','Автоматическая проверка выключена.')
            if not self.auto.get() else t('No series followed.','Нет отслеживаемых серий.'),fg=SUB)

    def follow(self):
        try:self.catalog.follow(self.selected,self.watch.get())
        except OSError as e:self.error(e)
        self.update_versions()
        if not self.refreshing:
            if not self.catalog.automatic():self.idle_message()
            elif self.watch.get() and (not self.tag or len(self.catalog.watching)==1):self.refresh()

    def refresh(self):
        if self.refreshing:return
        self.refreshing=True
        self.check_now.config(state='disabled')
        self.check_text.config(text=self.t('Checking GitHub…','Проверка GitHub…'),fg=SUB)
        def worker():
            try:tags=builds.fetch()
            except Exception:tags=None
            self.events.put(('releases',tags))
        threading.Thread(target=worker,daemon=True,name='DoomPascal releases').start()

    def got_releases(self,tags):
        self.refreshing=False
        self.check_now.config(state='normal')
        t=self.t
        if tags is None:
            cached=any(self.catalog.tags.values())
            msg=t('GitHub unavailable. Showing the saved list.','GitHub недоступен. Показан сохранённый список.') if cached else t(
                'Could not load releases. Try again later.','Не удалось получить список версий. Попробуйте позже.')
            self.check_text.config(text=msg,fg='#ffc486')
            return
        if self.tag==self.catalog.latest(self.selected):self.tag=None
        try:self.catalog.replace(tags)
        except OSError:
            self.check_text.config(text=t('Could not save the list.','Не удалось сохранить список.'),fg='#ffc486')
        else:
            self.check_text.config(text=t('List updated. Downloads open in your browser.',
                'Список обновлён. Скачивание через браузер.'),fg=SUB)
        self.update_versions()

    def release(self):
        if not self.tag:return
        try:
            os.startfile(builds.page(self.tag))
            self.catalog.opened(self.tag)
        except (OSError,ValueError) as e:self.error(e)
        self.update_versions()

    def back(self):
        self.switch(self.launch)

    def enter(self,event):
        if self.page!=self.launch or self.busy:return
        if isinstance(event.widget,tk.Button):event.widget.invoke()
        else:self.run()
        return 'break'

    def close(self):
        if self.busy:
            messagebox.showinfo('DoomPascal',self.t('Wait for the check or file restoration to finish.',
                'Дождитесь окончания проверки или восстановления файлов.'),parent=self.root)
            return
        self.root.destroy()

    def describe(self):
        if self.busy:return
        p=self.gpu.get('profile')
        name='RT Off' if lab.options(self.mode.get())['off'] else {'rt_off':'RT Off','rt_off_native':'RT Off',
             'pascal':'Pascal','native_rt':'RT Performance'}.get(p,'—')
        self.status.config(text='Vulkan '+self.gpu.get('vulkan','—')+'  ·  '+self.t('Profile ','Профиль ')+name,fg=SUB)
        if lab.CPU and self.gpu.get('avx2')=='no':
            self.status.config(text=self.status.cget('text')+self.t('  ·  AVX fallback','  ·  Эмуляция на AVX'))
        elif self.gpu.get('avx2')=='no':
            self.status.config(text=self.status.cget('text')+self.t('  ·  No AVX2. The game may crash.',
                '  ·  Нет AVX2. Возможен вылет.'),fg='#ffc486')
        if self.gpu.get('preflight')=='blocked':
            self.status.config(text=self.t('GPU check failed. See Report a problem.',
                'Проверка видеокарты не пройдена. Откройте «Сообщить об ошибке».'),fg='#ffc486')

    def set_selection(self,pair):
        self.selection=pair
        client,game=pair
        self.method='Xbox' if isinstance(client,self.api.xbox.Package) else 'Steam' if client else 'Direct'
        labels={'Direct':self.t('Direct launch','Прямой запуск'),'Steam':self.t('Launch via Steam','Запуск через Steam'),
                'Xbox':'Xbox / Microsoft Store'}
        self.source.config(text=labels[self.method] if game else '')
        self.path.set(str(game) if game else self.t('Game not found. Click Browse…','Игра не найдена. Нажмите «Обзор…»'))
        self.pathbox.xview_moveto(1 if game else 0)

    def browse(self):
        if self.busy:return
        path=filedialog.askdirectory(parent=self.root,mustexist=True,title=self.t('Select the DOOM folder','Выберите папку DOOM'))
        if not path:return
        try:
            client,game=self.api.installations.selection(Path(path))
            if not game:raise RuntimeError('Select the DOOM folder containing DOOMTheDarkAges.exe and base.')
            if not client:self.api.installations.validate_direct(game)
            self.set_selection((client,game))
            self.describe()
        except Exception as e:self.error(e)

    def error(self,e):
        msg=str(e)
        if self.api.RU:msg=self.api.ERRORS.get(msg,msg)
        if self.p.STATE.exists():msg+='\n\n'+lab.EXE+' --restore'
        messagebox.showerror('DoomPascal',msg,parent=self.root)

    def notify(self,event,*args):
        self.events.put(('status',event,args))

    def confirm(self,game,fp):
        answer=queue.Queue()
        self.events.put(('confirm',game,fp,answer))
        return answer.get()

    def begin(self,kind,fn):
        self.busy=True
        if kind=='play':self.status.config(text=self.t('Preparing…','Подготовка…'),fg=SUB)
        for b in [self.pick,self.play,*self.radios]:b.config(state='disabled')
        def worker():
            try:self.events.put(('done',kind,fn(),None))
            except Exception as e:self.events.put(('done',kind,None,e))
        threading.Thread(target=worker,daemon=False).start()

    def discover(self):
        try:selection=self.p.locate()
        except (RuntimeError,OSError):selection=(None,None)
        try:self.p.run('diagnose',self.notify)
        except Exception as e:return selection,e
        return selection,None

    def run(self):
        if self.busy:return
        if lab.CPU and self.cpu_check and 'Failed' in self.cpu_check:
            self.error(RuntimeError(self.t('Run the CPU test again before playing.','Повторите проверку CPU перед запуском.')))
            return
        if not self.selection[1]:
            self.browse()
            return
        mode=self.mode.get()
        opts=lab.options(mode)
        self.stage='preparing'
        self.activity=reports.Run(self.p.HOME,self.version,self.p.gpucheck.REPORT,self.method,
                                  not opts['no_intro'],opts['off'])
        self.activity.info['lab_mode']=mode
        def play():
            with lab.capture(self.activity.capture):
                return self.p.run('play',self.notify,selection=self.selection,confirm=self.confirm,**opts)
        self.begin('play',play)

    def cpu_test(self):
        if self.busy:return
        self.test_text.config(text=self.t('Testing…','Идёт проверка…'),fg=SUB)
        def run():
            test=subprocess.run([str(self.p.ROOT/'cpu-test.exe')],cwd=self.p.ROOT,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
            output=test.stdout.decode('ascii','replace')
            count=sum(line.startswith('PASS ') for line in output.splitlines())
            return count,test.returncode==0 and count==10,output
        self.begin('cpu-test',run)

    def progress(self,event,args):
        t=self.t
        if self.activity:self.activity.record(event,args)
        if event in ('checking','waiting','running','preloaded','snapshot','off','native','no_frame'):self.stage=event
        msg=self.api.MESSAGES.get(event)
        if event=='running':
            msg=t('Game running. Shaders processed: ','Игра запущена. Обработано шейдеров: ')+str(args[0])
        if event=='preloaded':msg=t('Shaders ready: ','Шейдеров в памяти: ')+str(args[0])
        if event=='snapshot':msg=t('Waiting for the first frame. Report updated.','Ожидание первого кадра. Отчёт обновлён.')
        if msg:self.status.config(text=msg,fg=SUB)

    def finished(self,kind,value,exc):
        self.busy=False
        for b in [self.pick,self.play,*self.radios]:b.config(state='normal')
        if kind=='cpu-test':
            count,ok,output=value if not exc else (0,False,'')
            self.cpu_check=f'{count}/10 PASS' if ok else f'Failed after {count}/10'
            self.test_text.config(text=f'{count}/10 PASS' if ok else self.t('CPU test failed','Ошибка проверки CPU'),fg='#91cd97' if ok else '#ffc486')
            if not ok:self.error(exc or RuntimeError(output[-1400:] or 'CPU test failed'))
            return
        if kind=='probe':
            if not exc:
                pair,exc=value
                self.set_selection(pair)
            self.gpu=reports.read_gpu(self.probe) if reports.stamp(self.probe)!=self.before_probe else {}
            if exc:
                self.last=None
                self.gpu['error_code']=report_files.error_code(exc)
            name=self.gpu.get('gpu',self.t('GPU unavailable','Видеокарта не определена'))
            if 'vram_mib' in self.gpu and self.gpu['vram_mib'].isdigit():
                name+=f" · {int(self.gpu['vram_mib'])/1024:.1f}".removesuffix('.0')+self.t(' GB',' ГБ')
            self.card.config(text=name[:47]+'…' if len(name)>48 else name)
            self.driver.config(text=self.t('Driver ','Драйвер ')+self.gpu.get('driver','—'))
            self.describe()
            self.update_versions()
            if self.page==self.diagnostic:self.show_report()
        else:
            self.last=self.activity.collect('launcher error' if exc else value,self.gpu)
            if exc:
                self.last['stage']=self.stage
                self.last['error_code']=report_files.error_code(exc)
                if getattr(exc,'winerror',None):self.last['win32_error']=str(exc.winerror)
            reports.remember(self.p.HOME,self.last)
            self.activity=None
            bad=self.last.get('game_exit','0x00000000')!='0x00000000' or self.last.get('present')==0
            self.status.config(text=self.t('Check the launch report.','Проверьте отчёт о запуске.') if bad else
                               self.api.MESSAGES.get(value,value),fg='#ffc486' if bad else '#91cd97')
            if self.page==self.diagnostic:self.show_report()
        if exc:
            msg=self.t('Check failed. See report.','Ошибка. Проверьте отчёт.')
            if kind=='probe' and self.gpu.get('rx5000_lab')=='not_eligible':
                msg=self.t('This build requires a compatible Radeon RX 5000.','Для этой сборки нужна совместимая Radeon RX 5000.')
            if kind=='probe' and self.gpu.get('polaris_lab')=='not_eligible':
                msg=self.t('This build requires a Radeon RX 470, 480, 570 or 580.','Для этой сборки нужна Radeon RX 470, 480, 570 или 580.')
            self.status.config(text=msg,fg='#ffc486')
            if kind!='probe':self.error(exc)

    def poll(self):
        for _ in range(100):
            try:event,*args=self.events.get_nowait()
            except queue.Empty:break
            if event=='status':self.progress(*args)
            elif event=='done':self.finished(*args)
            elif event=='releases':self.got_releases(*args)
            elif event=='confirm':
                game,fp,answer=args
                msg=self.t('Unknown build. Only launch if you trust this installation. Continue?',
                    'Неизвестная сборка. Продолжайте, только если доверяете установке. Запустить?')
                answer.put(messagebox.askyesno('DoomPascal',f'{msg}\n\n{game}\nSHA-256 {fp}',default='no',parent=self.root))
        self.root.after(90,self.poll)

def start(api):
    ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk()
    Window(root,api)
    root.mainloop()
