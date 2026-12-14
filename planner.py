import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import sqlite3, os, datetime as dt
from pathlib import Path
D=dt.date
ROOT=Path(os.getenv('LOCALAPPDATA',str(Path.home()))) / 'WorkloadPlanner'
ROOT.mkdir(parents=True,exist_ok=True)
db=sqlite3.connect(ROOT/'planner.sqlite3'); db.execute('PRAGMA foreign_keys=ON')
db.executescript('''CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY,name TEXT NOT NULL,capacity REAL NOT NULL CHECK(capacity>0)); CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,name TEXT NOT NULL,employee INTEGER NOT NULL REFERENCES employees(id),parent INTEGER REFERENCES tasks(id) ON DELETE CASCADE,start TEXT NOT NULL,finish TEXT NOT NULL,hours REAL NOT NULL CHECK(hours>=0));''')
def employees(): return db.execute('SELECT * FROM employees ORDER BY name').fetchall()
def tasks(): return db.execute('SELECT * FROM tasks ORDER BY id').fetchall()
def monday(d): return d-dt.timedelta(days=d.weekday())
def descendants(i, rows):
    out=[]
    for t in rows:
        if t[3]==i: out.extend([t]+descendants(t[0],rows))
    return out
def weekly(t,w):
    a,b=D.fromisoformat(t[4]),D.fromisoformat(t[5]); lo=max(a,w); hi=min(b,w+dt.timedelta(days=6)); return t[6]*sum((lo+dt.timedelta(days=i)).weekday()<5 for i in range(max(0,(hi-lo).days+1)))/5
class App(tk.Tk):
 def __init__(self):
    super().__init__(); self.title('Workload Planner 1.0'); self.geometry('1250x760'); self.minsize(850,500)
    style=ttk.Style(self); style.theme_use('clam'); style.configure('Treeview',rowheight=27); style.configure('TButton',padding=6)
    bar=ttk.Frame(self,padding=10); bar.pack(fill='x'); ttk.Label(bar,text='WORKLOAD PLANNER',font=('Segoe UI',18,'bold')).pack(side='left'); self.year=tk.StringVar(value=str(D.today().isocalendar().year)); ttk.Label(bar,text='ISO-год').pack(side='left',padx=(25,5)); y=ttk.Combobox(bar,textvariable=self.year,values=list(range(2000,2101)),width=7,state='readonly'); y.pack(side='left'); y.bind('<<ComboboxSelected>>',lambda e:self.refresh())
    self.tabs=ttk.Notebook(self); self.tabs.pack(fill='both',expand=True,padx=10,pady=5)
    self.et=self.make_table('Сотрудники',('name','capacity'),('Сотрудник','Часов / неделю'),self.edit_employee,self.delete_employee)
    self.tt=self.make_table('Задачи',('name','employee','parent','start','finish','hours'),('Задача','Исполнитель','Родитель','Начало','Окончание','Часов / неделю'),self.edit_task,self.delete_task)
    for title,attr in [('Диаграмма Ганта','gantt'),('Загрузка','load')]:
        f=ttk.Frame(self.tabs); self.tabs.add(f,text=title); c=tk.Canvas(f,bg='white',highlightthickness=0); sx=ttk.Scrollbar(f,orient='horizontal',command=c.xview); sy=ttk.Scrollbar(f,orient='vertical',command=c.yview); c.configure(xscrollcommand=sx.set,yscrollcommand=sy.set); sx.pack(side='bottom',fill='x'); sy.pack(side='right',fill='y'); c.pack(fill='both',expand=True); setattr(self,attr,c)
    self.status=ttk.Label(self,text=str(ROOT/'planner.sqlite3'),padding=6); self.status.pack(fill='x'); self.refresh()
 def make_table(self,title,cols,labels,edit,delete):
    f=ttk.Frame(self.tabs,padding=8); self.tabs.add(f,text=title); b=ttk.Frame(f); b.pack(fill='x'); ttk.Button(b,text='Добавить',command=lambda:edit(None)).pack(side='left'); tree=ttk.Treeview(f,columns=cols,show='headings',selectmode='browse'); ttk.Button(b,text='Редактировать',command=lambda:edit(int(tree.selection()[0])) if tree.selection() else None).pack(side='left',padx=5); ttk.Button(b,text='Удалить',command=lambda:delete(int(tree.selection()[0])) if tree.selection() else None).pack(side='left'); tree.bind('<Double-1>',lambda e:edit(int(tree.selection()[0])) if tree.selection() else None)
    for c,l in zip(cols,labels): tree.heading(c,text=l); tree.column(c,width=230 if c=='name' else 130)
    s=ttk.Scrollbar(f,command=tree.yview); tree.configure(yscrollcommand=s.set); s.pack(side='right',fill='y'); tree.pack(fill='both',expand=True,pady=8); return tree
 def dialog(self,title,fields,save):
    w=tk.Toplevel(self); w.title(title); w.transient(self); w.grab_set(); w.resizable(False,False); vs={}
    for i,(key,label,value,options) in enumerate(fields):
        ttk.Label(w,text=label).grid(row=i,column=0,sticky='w',padx=12,pady=6); v=tk.StringVar(value=str(value)); vs[key]=v; widget=ttk.Combobox(w,textvariable=v,values=options,state='readonly',width=43) if options is not None else ttk.Entry(w,textvariable=v,width=46); widget.grid(row=i,column=1,padx=12,pady=6)
    def go():
        try: save({k:v.get() for k,v in vs.items()}); db.commit()
        except (ValueError,sqlite3.Error) as e: db.rollback(); messagebox.showerror('Ошибка',str(e),parent=w); return
        w.destroy(); self.refresh()
    ttk.Button(w,text='Сохранить',command=go).grid(row=len(fields),column=1,sticky='e',padx=12,pady=12)
 def edit_employee(self,i):
    old=next((e for e in employees() if e[0]==i),(None,'',40))
    def save(v):
        n=v['name'].strip(); c=float(v['capacity']);
        if not n or not 0<c<=168: raise ValueError('Укажите имя и фонд от 0 до 168 часов.')
        if i: db.execute('UPDATE employees SET name=?,capacity=? WHERE id=?',(n,c,i))
        else: db.execute('INSERT INTO employees(name,capacity) VALUES (?,?)',(n,c))
    self.dialog('Сотрудник',[('name','ФИО',old[1],None),('capacity','Часов в неделю',old[2],None)],save)
 def delete_employee(self,i):
    if db.execute('SELECT 1 FROM tasks WHERE employee=?',(i,)).fetchone(): messagebox.showwarning('Удаление','Сначала переназначьте или удалите задачи сотрудника.'); return
    if messagebox.askyesno('Удаление','Удалить сотрудника?'): db.execute('DELETE FROM employees WHERE id=?',(i,)); db.commit(); self.refresh()
 def edit_task(self,i):
    es=employees(); ts=tasks()
    if not es: messagebox.showinfo('Задачи','Сначала добавьте сотрудника.'); return
    today=D.fromisocalendar(int(self.year.get()),1,1); old=next((t for t in ts if t[0]==i),(None,'',es[0][0],None,str(today),str(today+dt.timedelta(days=4)),20)); em={f'{e[0]} — {e[1]}':e[0] for e in es}; excluded={i}|{t[0] for t in descendants(i,ts)} if i else set(); ps={'Нет':None,**{f'{t[0]} — {t[1]}':t[0] for t in ts if t[0] not in excluded}}
    def save(v):
        n=v['name'].strip(); a=D.fromisoformat(v['start']); b=D.fromisoformat(v['finish']); h=float(v['hours']); p=ps[v['parent']]; e=em[v['employee']]
        if not n or b<a or not 0<=h<=1000: raise ValueError('Проверьте название, даты и трудозатраты.')
        if i:
            delta=a-D.fromisoformat(old[4]); children=descendants(i,ts)
            if delta.days and children and messagebox.askyesno('Перенос','Сдвинуть все подзадачи на столько же дней?'):
                for t in children: db.execute('UPDATE tasks SET start=?,finish=? WHERE id=?',(str(D.fromisoformat(t[4])+delta),str(D.fromisoformat(t[5])+delta),t[0]))
            db.execute('UPDATE tasks SET name=?,employee=?,parent=?,start=?,finish=?,hours=? WHERE id=?',(n,e,p,str(a),str(b),h,i))
        else: db.execute('INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES (?,?,?,?,?,?)',(n,e,p,str(a),str(b),h))
    self.dialog('Задача',[('name','Название',old[1],None),('employee','Исполнитель',next(k for k,v in em.items() if v==old[2]),list(em)),('parent','Родительская задача',next((k for k,v in ps.items() if v==old[3]),'Нет'),list(ps)),('start','Начало (ГГГГ-ММ-ДД)',old[4],None),('finish','Окончание (ГГГГ-ММ-ДД)',old[5],None),('hours','Часов за полную неделю',old[6],None)],save)
 def delete_task(self,i):
    if messagebox.askyesno('Удаление','Удалить задачу и все её подзадачи?'): db.execute('DELETE FROM tasks WHERE id=?',(i,)); db.commit(); self.refresh()
 def refresh(self):
    es=employees(); ts=tasks(); names={e[0]:e[1] for e in es}; tn={t[0]:t[1] for t in ts}; parents={t[3] for t in ts}; year=int(self.year.get()); weeks=[D.fromisocalendar(year,w,1) for w in range(1,D(year,12,28).isocalendar().week+1)]
    for tree in (self.et,self.tt): tree.delete(*tree.get_children())
    for e in es: self.et.insert('', 'end',iid=str(e[0]),values=e[1:])
    def walk(p=None,depth=0):
        for t in ts:
            if t[3]==p:
                yield t,depth
                yield from walk(t[0],depth+1)
    ordered=list(walk())
    for t,d in ordered: self.tt.insert('','end',iid=str(t[0]),values=('    '*d+t[1],names[t[2]],tn.get(t[3],''),t[4],t[5],t[6]))
    for c in (self.gantt,self.load):
        c.delete('all'); c.create_text(12,18,anchor='w',text='Задача / сотрудник' if c==self.gantt else 'Сотрудник',font=('Segoe UI',10,'bold'))
        for j,w in enumerate(weeks):
            x=270+j*46; c.create_rectangle(x,0,x+46,44,fill='#e8eef5',outline='white'); c.create_text(x+23,12,text=str(j+1)); c.create_text(x+23,30,text=w.strftime('%d.%m'),font=('Segoe UI',8))
    for r,(t,d) in enumerate(ordered):
        y=46+r*30; self.gantt.create_text(10+d*12,y+15,anchor='w',text=(t[1]+' / '+names[t[2]])[:max(10,38-d*2)],font=('Segoe UI',9));
        for j,w in enumerate(weeks):
            x=270+j*46; active=D.fromisoformat(t[4])<=w+dt.timedelta(days=6) and D.fromisoformat(t[5])>=w; self.gantt.create_rectangle(x,y,x+46,y+29,fill=('#64748b' if t[0] in parents else '#2876b5') if active else '#f1f5f9',outline='white')
    for r,e in enumerate(es):
        y=46+r*34; self.load.create_text(10,y+16,anchor='w',text=e[1]);
        for j,w in enumerate(weeks):
            h=sum(weekly(t,w) for t in ts if t[2]==e[0] and t[0] not in parents); pct=h/e[2]*100; x=270+j*46; color='#c03939' if pct>100 else '#e6b44a' if pct>80 else '#8bc8a5' if pct else '#f1f5f9'; self.load.create_rectangle(x,y,x+46,y+33,fill=color,outline='white'); self.load.create_text(x+23,y+16,text=f'{pct:.0f}%',font=('Segoe UI',9))
    y=46+len(es)*34; self.load.create_text(10,y+16,anchor='w',text='Итого по отделу',font=('Segoe UI',10,'bold'))
    for j,w in enumerate(weeks):
        h=sum(weekly(t,w) for t in ts if t[0] not in parents); cap=sum(e[2] for e in es); pct=h/cap*100 if cap else 0; x=270+j*46; self.load.create_rectangle(x,y,x+46,y+33,fill='#c03939' if pct>100 else '#e6b44a' if pct>80 else '#8bc8a5' if pct else '#f1f5f9',outline='white'); self.load.create_text(x+23,y+16,text=f'{pct:.0f}%')
    self.gantt.configure(scrollregion=(0,0,270+46*len(weeks),max(100,46+30*len(ts)))); self.load.configure(scrollregion=(0,0,270+46*len(weeks),max(100,y+34)))
if __name__=='__main__': App().mainloop()
