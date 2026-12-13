from __future__ import annotations
import argparse,json,sys,traceback
from pathlib import Path
from .config import Settings
from .database import connect
from .ingest import ingest
from .discover import analyze
from .report import export_run
from .evidence import verify_run
from .meta import learn
from .knowledge import import_file

def main(argv=None):
    parser=argparse.ArgumentParser(prog='mcr-meta',description='Investigacao de padroes local (sem LLM)')
    sub=parser.add_subparsers(dest='command',required=True)
    for cmd in ('ingest','analyze','run','learn','status'):
        p=sub.add_parser(cmd);p.add_argument('--config',required=True,help='Caminho do arquivo configuracao.json')
    know=sub.add_parser('import-knowledge');know.add_argument('--config',required=True);know.add_argument('--file',required=True)
    verify=sub.add_parser('verify');verify.add_argument('--run',required=True)
    args=parser.parse_args(argv)
    if args.command=='verify':
        r=verify_run(args.run)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r['passed'] else 3
    cfg=Settings.load(args.config);cfg.ensure()
    db=connect(cfg.workspace)
    try:
        if args.command=='import-knowledge':
            result=import_file(db,args.file)
            print('IMPORT KNOWLEDGE:',json.dumps(result,ensure_ascii=False));return 0
        if args.command=='status':
            v={'files':db.execute('SELECT count(*) FROM sources').fetchone()[0],
               'datasets':db.execute('SELECT count(*) FROM datasets').fetchone()[0],
               'series':db.execute('SELECT count(*) FROM series').fetchone()[0],
               'points':db.execute('SELECT count(*) FROM points').fetchone()[0],
               'formulas':db.execute('SELECT count(*) FROM formulas').fetchone()[0],
               'formula_links':db.execute('SELECT count(*) FROM relations').fetchone()[0],
               'strategies':db.execute('SELECT count(*) FROM strategies').fetchone()[0]}
            print(json.dumps(v,indent=2,ensure_ascii=False));return 0
        if args.command=='run' and db.execute('SELECT count(*) FROM strategies').fetchone()[0]==0:
            result=learn(db,seed=cfg.random_seed)
            print('META PRIMEIRA APRENDIZAGEM:',json.dumps({'selected':result['selected'],'holdout':result['holdout_selected_once']},ensure_ascii=False))
        if args.command in ('ingest','run'):
            result=ingest(cfg,db)
            print('INGEST:',json.dumps(result,ensure_ascii=False))
            if args.command=='ingest':return 0 if not result['errors'] else 2
        if args.command=='learn':
            result=learn(db,seed=cfg.random_seed)
            out=Path(cfg.workspace)/'meta_aprendizado.json'
            out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
            print('META:',json.dumps({'selected':result['selected'],'holdout':result['holdout_selected_once'],
                                     'artifact':str(out)},ensure_ascii=False))
            return 0
        if args.command in ('analyze','run'):
            findings,stats,pending=analyze(cfg,db)
            out=export_run(cfg,db,findings,stats,pending)
            print('ANALYZE:',json.dumps({'findings':len(findings),'stats':stats,
                                        'pending':len(pending),'results':str(out)},ensure_ascii=False))
            return 0
    finally:db.close()
    return 0

if __name__=='__main__':sys.exit(main())
