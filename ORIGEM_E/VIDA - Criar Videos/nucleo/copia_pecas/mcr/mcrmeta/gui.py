"""Interface local opcional (Tkinter). Processamento em thread, nunca bloqueia a UI.
   Executa codigo local validado; NAO acessa Internet; NAO executa dados recebidos.
"""
from __future__ import annotations
import json,queue,threading,traceback
from pathlib import Path

def start_gui():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    from .config import Settings
    from .database import connect
    from .ingest import ingest
    from .discover import analyze
    from .meta import learn
    from .report import export_run
    from .knowledge import import_file

    root=tk.Tk();root.title('MCR-META V3 — Investigador autonomo de padroes')
    root.geometry('900x690');root.minsize(730,540)
    q=queue.Queue();busy=[False]
    source=tk.StringVar(value='');workspace=tk.StringVar(value=str(Path.home()/'MCR_META_WORKSPACE'))
    seeds=tk.StringVar(value='');knowledge=tk.StringVar(value='');device=tk.StringVar(value='auto')
    max_series=tk.StringVar(value='96');max_pairs=tk.StringVar(value='150');max_findings=tk.StringVar(value='400')
    st=tk.StringVar(value='Pronto. Selecione uma pasta com Excel/JSON/CSV.')
    f=ttk.Frame(root,padding=14);f.pack(fill='both',expand=True)
    f.columnconfigure(1,weight=1)

    def browse_directory(var):
        path=filedialog.askdirectory()
        if path:var.set(path)
    def browse_file(var):
        path=filedialog.askopenfilename(filetypes=[('JSON','*.json'),('Todos','*.*')])
        if path:var.set(path)
    def field(label,var,row,browse=None):
        ttk.Label(f,text=label).grid(row=row,column=0,sticky='w',pady=5)
        ttk.Entry(f,textvariable=var).grid(row=row,column=1,sticky='ew',padx=(8,8),pady=5)
        if browse:ttk.Button(f,text='Selecionar',command=lambda:browse(var)).grid(row=row,column=2,sticky='ew')
    field('Pasta dos dados:',source,0,browse_directory)
    field('Workspace:',workspace,1,browse_directory)
    field('Sementes (opcional):',seeds,2,browse_file)
    field('Mineradores (opcional):',knowledge,3,browse_file)
    ttk.Label(f,text='Dispositivo:').grid(row=4,column=0,sticky='w')
    combo=ttk.Combobox(f,textvariable=device,values=('auto','cpu','cuda'),state='readonly',width=10)
    combo.grid(row=4,column=1,sticky='w',padx=8)
    opts=ttk.Frame(f);opts.grid(row=5,column=0,columnspan=3,sticky='ew',pady=10)
    for var,label in [(max_series,'Max. series'),(max_pairs,'Max. pares'),(max_findings,'Max. descobertas')]:
        ttk.Label(opts,text=label).pack(side='left',padx=3)
        ttk.Entry(opts,textvariable=var,width=9).pack(side='left',padx=(0,12))

    buttons=ttk.Frame(f);buttons.grid(row=6,column=0,columnspan=3,sticky='w')
    log=tk.Text(f,height=22,wrap='word');log.grid(row=8,column=0,columnspan=3,sticky='nsew',pady=10)
    f.rowconfigure(8,weight=1)
    ttk.Label(f,textvariable=st).grid(row=7,column=0,columnspan=3,sticky='w',pady=(7,0))
    log.insert('end','Programa offline. Padrões encontrados são hipóteses/observações até validação.\n')

    def launch(action):
        if busy[0]:return
        try:
            c=Settings(roots=[source.get().strip()],workspace=workspace.get().strip(),
                       seed_file=seeds.get().strip() or None,device=device.get(),
                       max_series=int(max_series.get()),max_pairs=int(max_pairs.get()),
                       max_findings=int(max_findings.get()))
            c.ensure()
        except Exception as err:
            messagebox.showerror('Configuracao invalida',str(err));return
        busy[0]=True;st.set(f'Executando: {action}...')
        def worker():
            db=None
            try:
                db=connect(c.workspace)
                if knowledge.get().strip():
                    out=import_file(db,knowledge.get().strip())
                    q.put('MINERADORES: '+json.dumps(out,ensure_ascii=False))
                if action=='run':
                    if db.execute('SELECT count(*) FROM strategies').fetchone()[0]==0:
                        learned=learn(db,c.random_seed)
                        q.put('META-APRENDIZADO: '+learned['selected'])
                    result=ingest(c,db)
                    q.put('INGESTAO: '+json.dumps(result,ensure_ascii=False))
                    finding,stats,pending=analyze(c,db)
                    rd=export_run(c,db,finding,stats,pending)
                    q.put('CONCLUIDO: '+str(rd))
                    q.put('PADROES: '+str(len(finding))+'\n'+json.dumps(stats,ensure_ascii=False,indent=2))
                elif action=='learn':
                    out=learn(db,c.random_seed)
                    q.put('META-APRENDIZADO: '+json.dumps({'best':out['selected'],'holdout':out['holdout_selected_once']},ensure_ascii=False))
                elif action=='ingest':
                    q.put('INGESTAO: '+json.dumps(ingest(c,db),ensure_ascii=False))
                q.put(('DONE',True))
            except Exception as err:
                q.put('ERRO: '+str(err)+'\n'+traceback.format_exc())
                q.put(('DONE',False))
            finally:
                if db:db.close()
        threading.Thread(target=worker,daemon=True).start()

    ttk.Button(buttons,text='Ler arquivos',command=lambda:launch('ingest')).pack(side='left',padx=4)
    ttk.Button(buttons,text='Aprender estrategias',command=lambda:launch('learn')).pack(side='left',padx=4)
    ttk.Button(buttons,text='Investigar tudo',command=lambda:launch('run')).pack(side='left',padx=4)
    def poll():
        try:
            while True:
                msg=q.get_nowait()
                if isinstance(msg,tuple) and msg[0]=='DONE':
                    busy[0]=False;st.set('Concluido' if msg[1] else 'Falha; consulte o log')
                else:
                    log.insert('end',str(msg)+'\n\n');log.see('end')
        except queue.Empty:pass
        root.after(100,poll)
    root.after(100,poll)
    root.mainloop()

def main():start_gui()

if __name__=='__main__':main()
