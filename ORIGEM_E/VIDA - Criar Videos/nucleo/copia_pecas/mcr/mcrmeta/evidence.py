"""Verificador externo da evidencia declarada; nunca confia em status autoproclamado."""
from __future__ import annotations
import json,hashlib
from pathlib import Path
from .database import sha_file,canonical_hash

def verify_run(run_dir,allow_stale=False):
    run_dir=Path(run_dir)
    manifest=json.loads((run_dir/'manifesto_fontes.json').read_text(encoding='utf-8'))
    summary=json.loads((run_dir/'resumo_para_ia.json').read_text(encoding='utf-8'))
    findings=[json.loads(s) for s in (run_dir/'padroes.jsonl').read_text(encoding='utf-8').splitlines() if s]
    errors=[];checked=0
    if summary['source_manifest_hash']!=canonical_hash(manifest):errors.append('hash_manifesto_divergente')
    verified_files={}
    for finding in findings:
        if finding.get('status')=='confirmado':errors.append(f'{finding.get("id")}: status confirmado sem gate externo')
        if not finding.get('evidence'):errors.append(f'{finding.get("id")}: sem evidencia')
        if not finding.get('method'):errors.append(f'{finding.get("id")}: metodo ausente')
        for ev in finding.get('evidence',[]):
            path=ev['source_path'];p=Path(path)
            official=manifest.get(path)
            if not official:errors.append(f'{finding.get("id")}: fonte fora do manifesto');continue
            if not p.is_file():errors.append(f'{finding.get("id")}: fonte ausente {path}');continue
            if path not in verified_files:verified_files[path]=sha_file(p)
            real=verified_files[path]
            if real!=official['sha256'] or real!=ev['sha256']:
                if not allow_stale:errors.append(f'{finding.get("id")}: fonte mudou {path}')
            checked+=1
        for test in finding.get('tests',[]):
            if not isinstance(test,dict) or not test.get('type') or not test.get('passed'):
                errors.append(f'{finding.get("id")}: teste declarado invalido')
    return {'passed':not errors,'findings':len(findings),'evidence_checked':checked,
            'files_hashed':len(verified_files),'errors':errors[:100],
            'warning':'Integridade local e coesao dos metadados, nao prova causalidade nem ausencia de fraude por usuario privilegiado.'}
