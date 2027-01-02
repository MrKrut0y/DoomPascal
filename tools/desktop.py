"""DoomPascal desktop UI. Only the Tk thread owns widgets and opens the browser."""
import ctypes
import subprocess
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import issue_report as reports
import report_files
import build_catalog as builds

CPU_TESTS=13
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
        self.selection=(None,None)
        self.cpu_check=None
        self.cpu_auto=tk.BooleanVar(value=False)
        self.polaris=tk.BooleanVar(value=False)
        self.cpu_eligible=self.polaris_eligible=False
        self.hint_timer=None
        self.hint_row=None
        self.help_icons={}
        self.extended=tk.BooleanVar(value=False)
        self.guard=tk.BooleanVar(value=False)
        self.mode=tk.IntVar(value=1)
        self.mode.trace_add('write',lambda *_:self.describe())
        self.scale=root.winfo_fpixels('1i')/96
        root.title('DoomPascal '+self.version.replace('-beta',' Beta'))
        root.configure(bg=BG)
        root.resizable(False,False)
        root.option_add('*Font','{Segoe UI} 10')
        root.option_add('*Label.background',BG)
        root.option_add('*Label.foreground',FG)
        root.option_add('*Frame.background',BG)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.launch=tk.Frame(root)
        self.launch.pack(fill='both',expand=True)
        self.hint=tk.Label(root,bg='#35383b',fg=FG,justify='left',anchor='w',
            font=('Segoe UI',9),wraplength=self.px(285),padx=self.px(11),pady=self.px(8),
            highlightthickness=1,highlightbackground='#666a6e')
        root.bind('<Unmap>',lambda e:self.hide_hint() if e.widget==root else None)
        root.bind('<Configure>',lambda e:self.hide_hint() if e.widget==root else None)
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
        for k in (1,2,3):
            root.bind(str(k),lambda e,k=k:self.mode.set(k) if self.page==self.launch and not self.busy else None)
        root.update_idletasks()
        w=max(self.px(600),self.launch.winfo_reqwidth())
        root.geometry(f'{w}x{self.launch.winfo_reqheight()}+{max(0,(root.winfo_screenwidth()-w)//2)}+{max(0,(root.winfo_screenheight()-self.launch.winfo_reqheight())//2)}')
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

    def apply_hardware(self):
        # Set defaults only on detection. Mode changes and CPU tests preserve the user's choice.
        self.cpu_eligible=self.gpu.get('cpu_support')=='avx_only'
        self.polaris_eligible=(self.gpu.get('preflight')=='candidate' and
            self.gpu.get('profile')=='rt_off' and self.gpu.get('polaris_off')=='1')
        self.cpu_auto.set(self.cpu_eligible)
        self.polaris.set(self.polaris_eligible)
        self.describe()

    def help_text(self,key):
        t=self.t
        if key=='cpu':
            return {
                'avx_only':t('Emulates some missing instructions on CPUs with AVX but no AVX2. This can reduce FPS.',
                             'Эмулирует часть недостающих инструкций на процессорах с AVX без AVX2. Это может снизить FPS.'),
                'avx2':t('Your CPU supports AVX2. It can run these instructions directly.',
                         'Процессор поддерживает AVX2 и выполняет эти инструкции сам. Эмуляция не нужна.'),
                'no_avx':t('The emulator needs AVX. It is unavailable on this system.',
                           'Для эмуляции нужен AVX. В этой системе он недоступен.')
            }.get(self.gpu.get('cpu_support'),t('Checks whether the CPU needs instruction emulation.',
                                               'Проверяет, нужна ли процессору эмуляция инструкций.'))
        if key=='polaris':
            if self.polaris_eligible:
                return t('Applies experimental Vulkan fixes for this Radeon. If the game crashes at startup, try turning this off.',
                         'Включает экспериментальные исправления Vulkan для этой Radeon. При вылете на старте попробуйте снять галочку.')
            return t('Experimental Vulkan fixes for compatible RX 470, 480, 570 and 580 cards only.',
                     'Исправления Vulkan для запуска игры на совместимых Radeon RX 470, 480, 570 и 580.')
        if key=='diagnostics':
            return t('Records GPU, CPU and memory activity. Checks Windows and BugSplat for crash details. Dumps stay out of the ZIP.',
                     'Записывает нагрузку на GPU, CPU и память. При вылете ищет сведения в Windows и BugSplat. Дамп в ZIP не попадает.')
        if key=='guard':
            return t('Temporarily pauses FSR frame generation during transitions. Requires RT Off and enables extended diagnostics.',
                     'При смене сцен временно приостанавливает генерацию кадров FSR. Работает в RT Off и включает расширенную диагностику.')
        if key=='follow':
            return t('Show notifications for new releases in the selected channel. Downloads open in your browser.',
                     'Показывает уведомления о новых версиях в выбранном канале. Скачать их можно через браузер.')
        return t('Checks GitHub when the launcher opens. You can still check manually if this is off.',
                 'Проверяет обновления на GitHub при открытии программы. Если выключить, останется ручная проверка.')

    def hide_hint(self):
        if self.hint_timer is not None:
            self.root.after_cancel(self.hint_timer)
            self.hint_timer=None
        self.hint.place_forget()
        self.hint_row=None

    def show_hint(self,row,key,delay=300):
        self.hide_hint()
        self.hint_row=row
        def display():
            self.hint_timer=None
            if self.hint_row!=row or not row.winfo_ismapped():return
            self.hint.config(text=self.help_text(key))
            pad=self.px(6)
            x=row.winfo_rootx()-self.root.winfo_rootx()
            y=row.winfo_rooty()-self.root.winfo_rooty()
            x=max(pad,min(x,self.root.winfo_width()-self.hint.winfo_reqwidth()-pad))
            below=y+row.winfo_height()+pad
            h=self.hint.winfo_reqheight()
            y=below if below+h<self.root.winfo_height() else y-h-pad
            self.hint.place(x=x,y=max(pad,y))
            self.hint.lift()
        self.hint_timer=self.root.after(delay,display)

    def add_help(self,row,button,key):
        button.pack(side='left')
        size=self.px(16)
        icon=tk.Canvas(row,width=size,height=size,highlightthickness=0,bg=BG,cursor='question_arrow')
        icon.create_oval(1,1,size-1,size-1,outline='#a0a5aa')
        icon.create_text(size/2,size/2,text='?',fill=FG,font=('Segoe UI',8,'bold'))
        icon.pack(side='left',padx=(self.px(4),0))
        self.help_icons[key]=icon
        def enter(event):
            if self.hint_row!=row:self.show_hint(row,key)
        def leave(event):
            widget=row.winfo_containing(event.x_root,event.y_root)
            if self.hint_row==row and widget not in (row,button,icon):self.hide_hint()
        for widget in (row,button,icon):
            widget.bind('<Enter>',enter)
            widget.bind('<Leave>',leave)
        button.bind('<ButtonPress-1>',lambda e:self.hide_hint())
        button.bind('<F1>',lambda e:self.show_hint(row,key,0))
        button.bind('<FocusOut>',lambda e:self.hide_hint())
        icon.bind('<Button-1>',lambda e:self.show_hint(row,key,0))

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
        for i,label in enumerate([t('Standard launch','Стандартный запуск'),t('Skip intros','Без заставок'),
                                  t('RT Off without intros','RT Off без заставок')],1):
            b=tk.Radiobutton(body,text=label,variable=self.mode,value=i,fg=FG,bg=BG,activebackground=BG,
                activeforeground='white',disabledforeground=SUB,selectcolor=BOX,relief='flat',cursor='hand2',
                padx=self.px(7),pady=self.px(5),highlightthickness=0)
            b.pack(anchor='w')
            self.radios.append(b)
        opts=tk.Frame(body)
        opts.pack(fill='x',pady=(self.px(8),0))
        opts.columnconfigure(0,weight=1)
        opts.columnconfigure(1,weight=1)
        self.controls=[]
        for i,(key,label,var) in enumerate([
            ('cpu',t('CPU fallback · Auto','Эмуляция CPU · Авто'),self.cpu_auto),
            ('polaris',t('Polaris · Experimental','Polaris · Экспериментально'),self.polaris),
            ('diagnostics',t('Extended diagnostics','Расширенная диагностика'),self.extended),
            ('guard',t('FSR guard · RT Off only','Защита FSR · Только RT Off'),self.guard)]):
            line=tk.Frame(opts)
            line.grid(row=i//2,column=i%2,sticky='ew',pady=self.px(1))
            b=tk.Checkbutton(line,text=label,variable=var,command=self.describe,bg=BG,fg=FG,activebackground=BG,
                   activeforeground=FG,disabledforeground='#a0a3a6',selectcolor=BOX,relief='flat',cursor='hand2',highlightthickness=0)
            self.add_help(line,b,key)
            self.controls.append(b)
        row=tk.Frame(body);row.pack(fill='x',pady=(self.px(8),0))
        self.test_button=self.button(row,t('Run CPU test','Проверить CPU'),self.cpu_test)
        self.test_button.pack(side='left')
        self.controls.append(self.test_button)
        self.test_text=tk.Label(row,text='',fg=SUB)
        self.test_text.pack(side='left',padx=self.px(12))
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
        self.help=tk.Label(body,fg=SUB,font=('Segoe UI',9),anchor='w',justify='left',wraplength=self.launch.winfo_reqheight(),
            text=t('Both buttons save the report and show it in File Explorer. For an existing issue, choose “Save report”. Review the ZIP before dragging it into the issue.',
            'Обе кнопки сохраняют отчёт и показывают его в Проводнике. Если обращение уже есть, нажмите «Сохранить отчёт». Проверьте архив и перетащите его в поле комментария.'))
        self.help.pack(fill='x',pady=(self.px(12),0))
        self.button(bar,t('Back','Назад'),self.back).pack(side='left')
        self.save_btn=self.button(bar,t('Save report','Сохранить отчёт'),lambda:self.prepare_report(False))
        self.save_btn.pack(side='left',padx=self.px(8))
        self.prepare_btn=self.button(bar,t('Prepare report and open GitHub','Подготовить отчёт и открыть GitHub'),lambda:self.prepare_report(True),True)
        self.prepare_btn.pack(side='right')

    def switch(self,new):
        self.hide_hint()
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
        if self.cpu_check:self.data=dict(self.data,cpu_test=self.cpu_check)
        self.visible=reports.summary(self.data)
        self.info.config(text=t('Current session','Текущий запуск') if self.activity else
            t('Last launch','Последний запуск')+' · '+self.data['launched'] if self.last else t('System check','Проверка системы'))
        self.details.config(state='normal');self.details.delete('1.0','end')
        self.details.insert('1.0',self.visible);self.details.config(state='disabled')
        self.switch(self.diagnostic)

    def prepare_report(self,open_issue):
        # Refresh the snapshot on click, particularly during a black screen.
        if self.activity:
            self.data=self.activity.collect('in progress',self.gpu)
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
        tk.Label(head,text=t('Running ','Запущена ')+self.version,fg=SUB).pack(side='right')
        self.series={
            'main':('Stable',t('Main releases with a version number. Older releases are also available.',
                'Основные версии с номером релиза. Можно выбрать и предыдущую версию.')),
            'beta':('Beta',t('Test releases with new fixes for CPUs and GPUs. Download the ZIP from GitHub.',
                'Тестовые версии с новыми исправлениями для процессоров и видеокарт. Архив скачивается с GitHub.'))}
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
            padx=self.px(10),pady=self.px(5),relief='flat',cursor='hand2',anchor='w',width=16)
        self.dropdown=tk.Menu(self.choose,tearoff=False,bg=BOX,fg=FG,activebackground=RED,activeforeground=FG)
        self.choose.configure(menu=self.dropdown)
        self.choose.pack(side='right')
        self.watch=tk.BooleanVar()
        follow_row=tk.Frame(pane)
        follow_row.pack(anchor='w',pady=(self.px(10),0))
        self.follow_btn=tk.Checkbutton(follow_row,text=t('Follow this channel','Следить за обновлениями'),variable=self.watch,
            command=self.follow,selectcolor=BOX,bg=BG,fg=FG,activebackground=BG,activeforeground=FG,
            cursor='hand2',highlightthickness=0)
        self.add_help(follow_row,self.follow_btn,'follow')
        self.tip=tk.Label(pane,fg='#ffc486',font=('Segoe UI',9),anchor='w')
        self.tip.pack(fill='x',pady=(self.px(3),0))
        tk.Frame(body,bg=EDGE,height=1).pack(fill='x')
        self.check_text=tk.Label(body,anchor='w',fg=SUB,font=('Segoe UI',9),
            text=t('Automatic checks are off.','Автоматическая проверка выключена.'))
        self.check_text.pack(fill='x',pady=(self.px(10),0))
        self.auto=tk.BooleanVar(value=not (self.p.HOME/builds.updates.DISABLED).exists())
        auto_row=tk.Frame(body)
        auto_row.pack(anchor='w',pady=(self.px(4),0))
        self.auto_btn=tk.Checkbutton(auto_row,variable=self.auto,command=self.set_auto,selectcolor=BOX,
            bg=BG,fg=FG,activebackground=BG,activeforeground=FG,cursor='hand2',highlightthickness=0,
            text=t('Check selected channels at startup','Проверять выбранные каналы при запуске'))
        self.add_help(auto_row,self.auto_btn,'updates')
        self.button(bar,t('Back','Назад'),self.back).pack(side='left')
        self.check_now=self.button(bar,t('Check now','Проверить сейчас'),self.refresh)
        self.check_now.pack(side='left',padx=self.px(8))
        self.open_build=self.button(bar,t('Open on GitHub ↗','Открыть на GitHub ↗'),self.release,True)
        self.open_build.pack(side='right')
        self.selected='beta'
        self.tag=None

    def show_versions(self):
        pending=self.catalog.pending()
        self.select_build(pending[0] if pending else self.selected if self.catalog.tags[self.selected] else 'main')
        self.switch(self.versions)

    def select_build(self,key):
        self.selected=key
        self.tag=None
        self.update_versions()

    def select_tag(self,tag):
        self.tag=tag
        label=tag[1:]
        self.choose.config(text=label+'  ▾',state='normal')
        self.open_build.config(state='normal')

    def update_versions(self):
        key=self.selected
        t=self.t
        pending=self.catalog.pending()
        count=len(pending)
        self.update_btn.config(text=self.update_title+(f' ({count})' if count else ''),
                               fg='#ffc486' if count else FG)
        for k,b in self.options.items():
            tag=self.catalog.latest(k)
            number=tag[1:] if tag else ''
            badge='  ●' if k in pending else ''
            title=self.series[k][0]+('  '+number if 0<len(number)<=9 else '')
            b.config(text=title+badge,bg='#424344' if k==key else BOX,
                     fg='#ffc486' if k in pending else FG)
        self.series_name.config(text=self.series[key][0])
        self.use.config(text=self.series[key][1])
        self.watch.set(key in self.catalog.watching)
        tip=''
        if key in pending:tip=t('New release available','Есть обновление')
        elif self.catalog.latest(key):
            published=builds.identify(self.catalog.latest(key))[1]
            if self.catalog.installed>published:tip=t('This copy is newer than GitHub.','Локальная версия новее опубликованной.')
            if self.catalog.installed==published:tip=t('You have the latest version.','У вас последняя версия.')
        self.tip.config(text=tip)
        tags=self.catalog.tags[key]
        self.dropdown.delete(0,'end')
        for tag in tags:
            label=tag[1:]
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
            if not self.auto.get() else t('No channels selected.','Каналы не выбраны.'),fg=SUB)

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
        self.hide_hint()
        self.root.destroy()

    def describe(self):
        if self.busy:return
        for b,eligible in zip(self.controls,(self.cpu_eligible,self.polaris_eligible)):
            b.config(state='normal' if eligible else 'disabled',cursor='hand2' if eligible else 'arrow')
        if self.mode.get()!=3:self.guard.set(False)
        self.controls[3].config(state='normal' if self.mode.get()==3 else 'disabled')
        if self.guard.get():self.extended.set(True)
        self.controls[2].config(state='disabled' if self.guard.get() else 'normal')
        p=self.gpu.get('profile')
        name='RT Off' if self.mode.get()==3 else {'rt_off':'RT Off','rt_off_native':'RT Off',
             'pascal':'Pascal','native_rt':'RT Performance'}.get(p,'—')
        self.status.config(text='Vulkan '+self.gpu.get('vulkan','—')+'  ·  '+self.t('Profile ','Профиль ')+name,fg=SUB)
        if self.gpu.get('cpu_support') in ('avx_only','no_avx'):
            avx=self.cpu_eligible
            note=(self.t('CPU fallback enabled','Эмуляция CPU включена') if self.cpu_auto.get() else self.t('CPU fallback disabled','Эмуляция CPU отключена')) if avx else self.t('AVX unavailable','Нет AVX')
            self.status.config(text=self.status.cget('text')+'  ·  '+note,fg='#ffc486')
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
        if self.api.RU:
            msg=self.api.ERRORS.get(msg,msg)
            if isinstance(e,self.p.launcher_config.ConfigError):
                msg='launcher.cfg: '+e.ru
        if self.p.STATE.exists():msg+='\n\nDoomPascal.exe --restore'
        messagebox.showerror('DoomPascal',msg,parent=self.root)

    def notify(self,event,*args):
        self.events.put(('status',event,args))

    def confirm(self,game,fp):
        answer=queue.Queue()
        self.events.put(('confirm',game,fp,answer))
        return answer.get()

    def begin(self,kind,fn):
        self.hide_hint()
        self.busy=True
        for b in [self.pick,self.play,*self.radios,*self.controls]:b.config(state='disabled')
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
        if not self.selection[1]:
            self.browse()
            return
        if self.cpu_check and 'Failed' in self.cpu_check and self.cpu_auto.get() and self.gpu.get('avx2')=='no':
            self.error(RuntimeError(self.t('Run the CPU test again.','Повторите проверку CPU.')))
            return
        mode=self.mode.get()
        settings=dict(diagnostics=self.extended.get(),cpu_auto=self.cpu_auto.get(),polaris=self.polaris.get(),fg_guard=self.guard.get())
        self.stage='preparing'
        self.activity=reports.Run(self.p.HOME,self.version,self.p.gpucheck.REPORT,self.method,mode==1,mode==3)
        self.activity.info.update(settings)
        self.begin('play',lambda:self.p.run('play',self.notify,selection=self.selection,no_intro=mode!=1,
                                           off=mode==3,confirm=self.confirm,**settings))

    def cpu_test(self):
        if self.busy:return
        self.test_text.config(text=self.t('Testing…','Идёт проверка…'),fg=SUB)
        def run():
            test=subprocess.run([str(self.p.ROOT/'cpu-test.exe')],cwd=self.p.ROOT,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
            output=test.stdout.decode('ascii','replace')
            count=sum(line.startswith('PASS ') for line in output.splitlines())
            return count,test.returncode==0 and count==CPU_TESTS,output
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
        for b in [self.pick,self.play,*self.radios,*self.controls]:b.config(state='normal')
        self.describe()
        if kind=='cpu-test':
            count,ok,output=value if not exc else (0,False,'')
            self.cpu_check=f'{count}/{CPU_TESTS} PASS' if ok else f'Failed after {count}/{CPU_TESTS}'
            self.test_text.config(text=self.cpu_check,fg='#91cd97' if ok else '#ffc486')
            if not ok:self.error(exc or RuntimeError(output[-1400:] or 'CPU test failed'))
            return
        if kind=='probe':
            if not exc:
                pair,exc=value
                self.set_selection(pair)
            self.gpu=reports.read_gpu(self.probe) if reports.stamp(self.probe)!=self.before_probe else {}
            self.apply_hardware()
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
            if self.last and self.last.get('result')=='interrupted':
                self.status.config(text=self.t('Recovered a partial report. Save it before playing again.',
                    'Сохраните отчёт о прерванном запуске перед следующей игрой.'),fg='#ffc486')
            elif self.last and self.last.get('_freeze',{}).get('device_lost'):
                self.status.config(text=self.t('Vulkan lost the GPU. Save the report.','Vulkan потерял доступ к GPU. Сохраните отчёт.'),fg='#ffc486')
            if self.page==self.diagnostic:self.show_report()
        else:
            self.last=self.activity.collect('launcher error' if exc else value,self.gpu)
            if exc:
                self.last['stage']=self.stage
                self.last['error_code']=report_files.error_code(exc)
                if getattr(exc,'winerror',None):self.last['win32_error']=str(exc.winerror)
            reports.remember(self.p.HOME,self.last)
            self.activity=None
            bad=(self.last.get('game_exit','0x00000000')!='0x00000000' or self.last.get('present')==0
                 or self.last.get('_freeze',{}).get('crash'))
            self.status.config(text=self.t('Check the launch report.','Проверьте отчёт о запуске.') if bad else
                               self.api.MESSAGES.get(value,value),fg='#ffc486' if bad else '#91cd97')
            if self.last.get('_freeze',{}).get('device_lost'):
                self.status.config(text=self.t('Vulkan lost the GPU. Save the report.','Vulkan потерял доступ к GPU. Сохраните отчёт.'),fg='#ffc486')
            if self.page==self.diagnostic:self.show_report()
        if exc:
            self.status.config(text=self.t('Check failed. See report.','Ошибка. Проверьте отчёт.'),fg='#ffc486')
            self.error(exc)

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
