"""Ingestao segura em fluxo de XLSX, XLSM, CSV, JSONL; JSON com teto de leitura.
   XLSX = OOXML ZIP+XML. Formula preservada, valor em cache nunca recalculado.
"""
from __future__ import annotations
import csv, json, re, os, math, zipfile, posixpath, datetime, io
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
from .database import sha_file,source_upsert,add_dataset,add_series
from .formulas import parse_refs,normalize

ALLOWED={'.csv','.tsv','.json','.jsonl','.ndjson','.xlsx','.xlsm'}
DATE_KEYS=re.compile(r'(?:^|[_ .-])(data|date|datetime|timestamp|time|dia|dt)(?:$|[_ .-])',re.I)
ID_KEYS=re.compile(r'^(id|entity|entity_id|produto_id|person_id|codigo|code)$',re.I)
ISO_DT=re.compile(r'^\d{4}-\d\d-\d\d')


def to_float(v):
    if isinstance(v,bool) or v is None: return None
    if isinstance(v,(int,float)):
        f=float(v)
        return f if math.isfinite(f) else None
    if isinstance(v,str):
        t=v.strip()
        if not t:return None
        # milhar PT-BR 1.234,56; ou en-US 1,234.56
        if ',' in t and '.' in t:
            t=t.replace('.','').replace(',','.') if t.rfind(',')>t.rfind('.') else t.replace(',','')
        elif ',' in t: t=t.replace(',','.') if t.count(',')==1 else t.replace(',','')
        try:
            v=float(t)
            return v if math.isfinite(v) else None
        except ValueError:return None
    return None

def to_date(v):
    if isinstance(v,(datetime.datetime,datetime.date)):
        return v.isoformat()[:10]
    if isinstance(v,str):
        t=v.strip()
        if ISO_DT.match(t):
            try: return datetime.date.fromisoformat(t[:10]).isoformat()
            except ValueError:pass
        for fmt in ('%d/%m/%Y','%d-%m-%Y','%Y/%m/%d','%m/%d/%Y'):
            try:return datetime.datetime.strptime(t[:10],fmt).date().isoformat()
            except ValueError:pass
    return None

def index_to_col(n):
    s=''
    while n:
        n,r=divmod(n-1,26);s=chr(65+r)+s
    return s

def col_to_index(s):
    n=0
    for c in s.upper():n=n*26+ord(c)-64
    return n

def excel_date(v,date1904=False):
    n=to_float(v)
    if n is None:return None
    try:
        base=datetime.datetime(1904,1,1) if date1904 else datetime.datetime(1899,12,30)
        return (base+datetime.timedelta(days=n)).isoformat()[:10]
    except (OverflowError,ValueError):return None

class TableSink:
    def __init__(self,db,source_id,group):
        self.db=db;self.ds=add_dataset(db,source_id,group);self.name=group
        self.fields={};self.n=0;self.counts=Counter();self.time_field=None;self.id_field=None
        self.batch=[]
    def push(self,row:dict,locator:str):
        if not isinstance(row,dict):return
        i=self.n;self.n+=1
        if self.time_field is None:
            self.time_field=next((k for k in row if DATE_KEYS.search(str(k)) and to_date(row.get(k))),None)
        if self.id_field is None:
            self.id_field=next((k for k in row if ID_KEYS.match(str(k))),None)
        when=to_date(row.get(self.time_field)) if self.time_field else None
        entity=str(row.get(self.id_field,'')) if self.id_field else None
        for k,v in row.items():
            num=to_float(v)
            if num is None:continue
            name=str(k)[:150]
            if name not in self.fields:self.fields[name]=add_series(self.db,self.ds,name)
            sid=self.fields[name]
            self.batch.append((sid,i,when,entity,num,locator+'#'+name));self.counts[sid]+=1
        if len(self.batch)>=5000:self.flush()
    def flush(self):
        if self.batch:
            self.db.executemany('INSERT INTO points(series_id,row_index,time_key,entity_key,value,locator) VALUES(?,?,?,?,?,?)',self.batch)
            self.batch.clear()
    def finish(self):
        self.flush()
        self.db.execute('UPDATE datasets SET row_count=?,time_column=?,id_column=? WHERE id=?',(self.n,self.time_field,self.id_field,self.ds))
        self.db.executemany('UPDATE series SET n=? WHERE id=?',((n,sid) for sid,n in self.counts.items()))


def flatten(obj,prefix='',max_depth=6):
    if max_depth<=0:return {}
    out={}
    for k,v in obj.items():
        path=prefix+'.'+str(k) if prefix else str(k)
        if isinstance(v,dict):out.update(flatten(v,path,max_depth-1))
        elif isinstance(v,(list,dict)):continue
        else:out[path]=v
    return out

def json_tables(obj,path='$',depth=0):
    if depth>12:return
    if isinstance(obj,list):
        if obj and all(isinstance(x,dict) for x in obj):
            yield path,((flatten(x),f'{path}[{i}]') for i,x in enumerate(obj))
            # nested lists inside objects can be separate datasets
            for i,x in enumerate(obj):
                for k,v in x.items():
                    if isinstance(v,list):
                        yield from json_tables(v,f'{path}[{i}].{k}',depth+1)
                    elif isinstance(v,dict) and any(isinstance(y,list) for y in v.values()):
                        yield from json_tables(v,f'{path}[{i}].{k}',depth+1)
        elif obj and all(isinstance(x,(int,float)) for x in obj):
            yield path,(({'value':x},f'{path}[{i}]') for i,x in enumerate(obj))
        else:
            for i,x in enumerate(obj): yield from json_tables(x,f'{path}[{i}]',depth+1)
    elif isinstance(obj,dict):
        if any(not isinstance(x,(list,dict)) for x in obj.values()):
            yield path,iter([(flatten(obj),path)])
        for k,v in obj.items():
            if isinstance(v,list):yield from json_tables(v,f'{path}.{k}',depth+1)
            elif isinstance(v,dict) and any(isinstance(y,list) for y in v.values()):
                yield from json_tables(v,f'{path}.{k}',depth+1)


def read_csv(p,db,sid):
    with p.open('r',encoding='utf-8-sig',errors='replace',newline='') as f:
        sample=f.read(8192);f.seek(0)
        try:dialect=csv.Sniffer().sniff(sample,delimiters=',;\t|')
        except csv.Error:dialect=csv.excel_tab if p.suffix.lower()=='.tsv' else csv.excel
        reader=csv.DictReader(f,dialect=dialect)
        sink=TableSink(db,sid,'table')
        for i,row in enumerate(reader,start=2):sink.push(row,f'line:{i}')
        sink.finish()

def read_json(p,db,sid,limit_bytes):
    if p.stat().st_size>limit_bytes:raise ValueError(f'JSON unico excede {limit_bytes} bytes; prefira JSONL/NDJSON em fluxo')
    with p.open(encoding='utf-8-sig') as f:data=json.load(f)
    for name,rows in json_tables(data):
        sink=TableSink(db,sid,name)
        for row,loc in rows:sink.push(row,loc)
        sink.finish()

def read_jsonl(p,db,sid):
    sink=TableSink(db,sid,'records')
    with p.open(encoding='utf-8-sig') as f:
        for i,line in enumerate(f,start=1):
            if not line.strip():continue
            obj=json.loads(line)
            if isinstance(obj,dict):sink.push(flatten(obj),f'line:{i}')
            elif isinstance(obj,(int,float)):sink.push({'value':obj},f'line:{i}')
    sink.finish()

def local(tag):return tag.rsplit('}',1)[-1]

def xlsx_sheets(z):
    wb=ET.fromstring(z.read('xl/workbook.xml'))
    rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    targets={n.attrib['Id']:n.attrib['Target'] for n in rel if 'Id' in n.attrib}
    date1904=False
    for n in wb.iter():
        if local(n.tag)=='workbookPr':date1904=n.attrib.get('date1904') in ('1','true')
    for n in wb.iter():
        if local(n.tag)!='sheet':continue
        rid=next((v for k,v in n.attrib.items() if local(k)=='id'),None)
        target=targets.get(rid,'')
        if target.startswith('/'):member=target.lstrip('/')
        else:member=posixpath.normpath(posixpath.join('xl',target))
        if member.startswith('xl/') and member in z.namelist():yield n.attrib.get('name','Sheet'),member,date1904

def xlsx_shared(z):
    if 'xl/sharedStrings.xml' not in z.namelist():return []
    out=[]
    # shared strings memory may become significant; documented limitation
    with z.open('xl/sharedStrings.xml') as f:
        for _,el in ET.iterparse(f,events=('end',)):
            if local(el.tag)=='si':
                out.append(''.join(t.text or '' for t in el.iter() if local(t.tag)=='t'))
                el.clear()
    return out

def xlsx_date_styles(z):
    if 'xl/styles.xml' not in z.namelist():return set()
    root=ET.fromstring(z.read('xl/styles.xml'))
    custom={}
    for n in root.iter():
        if local(n.tag)=='numFmt':custom[int(n.attrib.get('numFmtId',0))]=n.attrib.get('formatCode','')
    dates=set()
    for n in root.iter():
        if local(n.tag)=='cellXfs':
            for i,xf in enumerate(n):
                fmt=int(xf.attrib.get('numFmtId',0))
                code=custom.get(fmt,'')
                if fmt in {14,15,16,17,18,19,20,21,22,45,46,47} or bool(re.search(r'(?<![A-Za-z])[ymdhHsS]{1,5}(?![A-Za-z])',re.sub(r'"[^"]*"','',code))):dates.add(i)
    return dates

def xlsx_rows(z,member,shared,date_styles,date1904):
    with z.open(member) as f:
        root=None
        for event,el in ET.iterparse(f,events=('start','end')):
            if event=='start' and root is None:root=el
            if event!='end' or local(el.tag)!='row':continue
            row={};formulas=[]
            for cell in el:
                if local(cell.tag)!='c':continue
                addr=cell.attrib.get('r','');mt=re.match(r'([A-Z]+)',addr)
                if not mt:continue
                cnum=col_to_index(mt.group(1));ty=cell.attrib.get('t','n');style=int(cell.attrib.get('s','0'))
                value=None;expr=None
                for part in cell:
                    t=local(part.tag)
                    if t=='v':value=part.text
                    elif t=='f':expr=part.text or ''
                    elif t=='is':value=''.join(x.text or '' for x in part.iter() if local(x.tag)=='t')
                if ty=='s':
                    try:value=shared[int(value)]
                    except (TypeError,ValueError,IndexError):value=None
                elif ty=='b':value=value=='1'
                elif ty in ('n',''):
                    x=to_float(value)
                    value=excel_date(x,date1904) if style in date_styles and x is not None else x
                row[cnum]=value
                if expr is not None:formulas.append((addr,expr,value))
            yield int(el.attrib.get('r','0')),row,formulas
            el.clear()
            if root is not None:root.clear()

def read_xlsx(p,db,sid):
    with zipfile.ZipFile(p) as z:
        bad=z.testzip()
        if bad: raise ValueError(f'ZIP corrompido em {bad}')
        # impedir ataques zip bomb (descomprimido soma > 4GB ou razao > 1000)
        infos=z.infolist()
        if sum(x.file_size for x in infos)>4*1024**3:raise ValueError('XLSX descomprimido maior que 4GB; excede limite de seguranca')
        if any(x.file_size>50*1024*1024 and x.file_size/max(1,x.compress_size)>1000 for x in infos):
            raise ValueError('XLSX com razao suspeita de compactacao')
        shared=xlsx_shared(z);styles=xlsx_date_styles(z)
        for sheet,member,date1904 in xlsx_sheets(z):
            sink=TableSink(db,sid,sheet)
            header=None
            for rnum,cells,formulas in xlsx_rows(z,member,shared,styles,date1904):
                if header is None:
                    header={j:str(v).strip()[:150] if v is not None else index_to_col(j) for j,v in cells.items()}
                    for addr,expr,cached in formulas:
                        record_formula(db,sid,sheet,addr,expr,cached)
                    continue
                record={header.get(j,index_to_col(j)):v for j,v in cells.items()}
                sink.push(record,f'{sheet}!row:{rnum}')
                for addr,expr,cached in formulas:record_formula(db,sid,sheet,addr,expr,cached)
            sink.finish()

def record_formula(db,sid,sheet,addr,expr,cached):
    refs=parse_refs(expr)
    db.execute('INSERT INTO formulas(source_id,sheet,cell,expression,cached_value,references_json,normalized) VALUES(?,?,?,?,?,?,?)',
               (sid,sheet,addr,expr,str(cached) if cached is not None else None,json.dumps(refs),normalize(expr)))
    for ref in refs:
        tgt=ref if '!' in ref else f'{sheet}!{ref}'
        db.execute('INSERT INTO relations(source_id,from_ref,to_ref,relation_type) VALUES(?,?,?,?)',
                   (sid,f'{sheet}!{addr}',tgt,'DEPENDS_ON'))

def walk_roots(roots,workspace):
    ws=Path(workspace).resolve();seen=set()
    for root in roots:
        rr=Path(root).resolve()
        for dirpath,dirs,files in os.walk(rr,followlinks=False):
            pp=Path(dirpath)
            dirs[:]=[x for x in dirs if not (pp/x).is_symlink() and (pp/x).resolve()!=ws and ws not in (pp/x).resolve().parents]
            for name in sorted(files):
                p=(pp/name)
                if p.suffix.lower() not in ALLOWED or p.is_symlink() or name.startswith('~$'):continue
                rp=p.resolve()
                if rp in seen or ws in rp.parents:continue
                seen.add(rp);yield rp

def ingest(cfg,db):
    result={'new':0,'unchanged':0,'errors':[],'datasets':0,'files_seen':0,'removed':0}
    seen=set()
    for p in walk_roots(cfg.roots,cfg.workspace):
        result['files_seen']+=1
        seen.add(str(p))
        try:
            if p.stat().st_size>cfg.max_file_mb*1024*1024:
                result['errors'].append(f'{p}: exceeds max_file_mb');continue
            digest=sha_file(p)
            before=db.execute('SELECT * FROM sources WHERE path=?',(str(p),)).fetchone()
            if before and before['sha256']==digest and before['status']=='ok':
                result['unchanged']+=1;continue
            # atomic por arquivo: parsing falho nunca deixa dataset parcial
            with db:
                if before:db.execute('DELETE FROM sources WHERE path=?',(str(p),))
                sid=source_upsert(db,p,digest,p.suffix.lower()[1:])
                ext=p.suffix.lower()
                if ext in ('.csv','.tsv'):read_csv(p,db,sid)
                elif ext in ('.jsonl','.ndjson'):read_jsonl(p,db,sid)
                elif ext=='.json':read_json(p,db,sid,cfg.json_max_mb*1024*1024)
                else:read_xlsx(p,db,sid)
            result['new']+=1
        except Exception as e:
            result['errors'].append(f'{p}: {type(e).__name__}: {e}')
            # Dados antigos da mesma fonte passam a status stale; excluidos da analise.
            with db:
                db.execute("UPDATE sources SET status='stale',note=? WHERE path=?",
                           (f'{type(e).__name__}: {e}'[:500],str(p)))
    # Fonte removida de qualquer pasta configurada nao deve persistir como dado atual.
    roots=[Path(r).resolve() for r in cfg.roots]
    for old in list(db.execute('SELECT path FROM sources')):
        op=Path(old['path'])
        if str(op) not in seen and any(op==r or r in op.parents for r in roots):
            with db:db.execute('DELETE FROM sources WHERE path=?',(str(op),))
            result['removed']+=1
    result['datasets']=db.execute('SELECT count(*) FROM datasets').fetchone()[0]
    result['series']=db.execute('SELECT count(*) FROM series').fetchone()[0]
    result['formulas']=db.execute('SELECT count(*) FROM formulas').fetchone()[0]
    return result
