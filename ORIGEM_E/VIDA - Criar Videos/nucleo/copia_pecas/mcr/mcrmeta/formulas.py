"""Conservador: extrai dependencia A1, sheet!A1, ranges; NUNCA executa formulas Excel."""
from __future__ import annotations
import re
CELL = r'\$?[A-Za-z]{1,3}\$?[1-9][0-9]{0,6}'
SHEET = r"(?:'(?:(?:[^']|'')+)'|[A-Za-z_][\w.]*)!"
REF = re.compile(rf"(?<![A-Za-z0-9_.])(?P<ref>(?:{SHEET})?{CELL}(?::{CELL})?)(?!\s*\()(?![A-Za-z0-9_.])")
STRING = re.compile(r'"(?:""|[^"])*"')

def col_number(ref):
    letters=re.match(r'\$?([A-Za-z]+)',ref)
    n=0
    if letters:
        for c in letters.group(1).upper():n=n*26+ord(c)-64
    return n

def parse_refs(expr:str)->list[str]:
    found=[]
    masked=STRING.sub('""',expr or '')
    for m in REF.finditer(masked):
        ref=m.group('ref')
        target=ref.rsplit('!',1)[-1].replace('$','')
        if col_number(target.split(':')[0])>16384:continue
        if ref not in found: found.append(ref)
    return found

def normalize(expr:str)->str:
    """Estrutura aproximada; igualdade de assinatura NAO implica equivalencia simbolica."""
    if not expr:return ''
    # referencias absolutas/relativas sao semanticamente relevantes; preservadas.
    masked=STRING.sub('<TEXTO>',expr.strip().upper())
    refs=parse_refs(masked)
    result=masked
    for r in sorted(refs,key=len,reverse=True):
        # Mantem forma de referencia, retira indices especificos (comparacao estrutural).
        result=result.replace(r.upper(),'<REF>')
    return re.sub(r'\s+','',result)
