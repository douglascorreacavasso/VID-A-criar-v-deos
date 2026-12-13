"""Fixtures reprodutiveis e inocuas. Gera CSV, JSONL, JSON, XLSX pequeno sem macros."""
from __future__ import annotations
import csv,json,math,random,zipfile
from pathlib import Path
from xml.sax.saxutils import escape


def _xlsx_example(path):
    # OOXML minimo; formula tem valor cached, mas NUNCA recalcula formula.
    sheet='''<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
    <row r="1"><c r="A1" t="inlineStr"><is><t>period</t></is></c><c r="B1" t="inlineStr"><is><t>base</t></is></c><c r="C1" t="inlineStr"><is><t>plus</t></is></c><c r="D1" t="inlineStr"><is><t>total</t></is></c></row>
    {rows}
    </sheetData></worksheet>'''
    rows=[]
    for i in range(2,48):
        a=i-1; b=a*2;c=a+5
        rows.append(f'<row r="{i}"><c r="A{i}"><v>{a}</v></c><c r="B{i}"><v>{b}</v></c><c r="C{i}"><v>{c}</v></c><c r="D{i}"><f>B{i}+C{i}</f><v>{b+c}</v></c></row>')
    files={
      '[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
      '_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
      'xl/workbook.xml':'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Operacoes" sheetId="1" r:id="rId1"/></sheets></workbook>',
      'xl/_rels/workbook.xml.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
      'xl/worksheets/sheet1.xml':sheet.replace('{rows}',''.join(rows))}
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():z.writestr(k,'<?xml version="1.0" encoding="UTF-8"?>'+v)


def generate(where:str|Path,seed=1337):
    p=Path(where);p.mkdir(parents=True,exist_ok=True)
    rng=random.Random(seed)
    with (p/'serie_temporal.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['date','index','signal','other','total','ghost_target'])
        import datetime
        start=datetime.date(2025,1,1)
        for t in range(180):
            date=start+datetime.timedelta(days=t)
            x=40+.06*t + 7*math.sin(2*math.pi*t/9)+rng.gauss(0,.12)
            other=20+t*.1
            ghost=3*x+5+(4 if t%7==3 else 0)
            w.writerow([date.isoformat(),t,round(x,6),round(other,6),round(x+other,6),round(ghost,6)])
    with (p/'outros_periodos.jsonl').open('w',encoding='utf-8') as f:
        for t in range(180):
            obj={'date':(datetime.date(2025,1,1)+datetime.timedelta(days=t)).isoformat(),
                 'counter':t,'special':10+4*math.sin(2*math.pi*t/9)}
            f.write(json.dumps(obj)+'\n')
    (p/'aninhado.json').write_text(json.dumps({'items':[{'index':i,'metrics':{'value':i*i%11,'other':i+1}} for i in range(30)]}),encoding='utf-8')
    _xlsx_example(p/'formulas.xlsx')
    return p

if __name__=='__main__':
    import sys
    p=generate(sys.argv[1] if len(sys.argv)>1 else 'sample_data')
    print('Arquivos demo:',p)
