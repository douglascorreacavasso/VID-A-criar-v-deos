"""Candidato local de câmera por cena. Jamais renderiza nem modifica o projeto."""
from copy import deepcopy
import json
import math
import re
from queue import Empty
from statistics import mean
from . import motor

CAMERAS = ('fixa','pan','zoom_in','travelling')
CONTEXTO = ('estatico','panoramica','aproximacao','indefinido')
ORIGEM = 'simulacao_propria'
SCHEMA = 'vida-camera-contextual/1'
PREFIXO = 'vida_camera_ctx_r04 '

def _ident(v):
    if not isinstance(v, str) or not re.fullmatch(r'[a-z0-9_-]{2,40}',v):
        raise ValueError('ID opaco de cena inválido')
    return v

def _numero(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

class MemoriaContextual:
    def __init__(self, grafo, opt_in=False):
        self.grafo=grafo
        self.opt_in=opt_in is True

    def observar(self,cena,perfil,camera,ssim,quadros):
        if not self.opt_in:
            return False
        _ident(cena)
        if perfil not in CONTEXTO or perfil=='indefinido' or camera not in CAMERAS or not _numero(ssim) or not 0<=ssim<=1 or type(quadros) is not int or not 1<=quadros<=300:
            raise ValueError('A observação precisa ser uma medida sintética válida')
        def escrita():
            g=self.grafo.g
            dado={'schema':SCHEMA,'cena':cena,'perfil':perfil,'camera':camera,'quadros':quadros}
            ident=PREFIXO+json.dumps(dado,sort_keys=True,separators=(',',':'))
            if g.con.execute('SELECT 1 FROM gep_episodios WHERE entrada=? AND origem=?',(ident,ORIGEM)).fetchone():
                return False
            # Uma mesma cena/câmera não conta mais de uma vez se o número de quadros variar.
            antigos=g.con.execute("SELECT entrada FROM gep_episodios WHERE entrada LIKE ? AND origem=? ORDER BY rowid DESC LIMIT 192",(PREFIXO+'%',ORIGEM)).fetchall()
            for (txt,) in antigos:
                try:
                    prev=json.loads(txt[len(PREFIXO):])
                    if prev.get('cena')==cena and prev.get('perfil')==perfil and prev.get('camera')==camera:
                        return False
                except (TypeError,ValueError):
                    pass
            with g.lote():
                no=g.no('camera_ctx_r04_'+perfil,'perfil sintético: '+perfil,camada='camera_ctx_r04',origem=ORIGEM)
                cam=g.no('camera_arm_r04_'+camera,'câmera candidata: '+camera,camada='camera_arm_r04',origem=ORIGEM)
                g.aresta(no,cam,'coativacao',.5,origem=ORIGEM)
                ep=g.episodio(entrada=ident,nos=[no,cam],origem=ORIGEM)
                g.feedback(ep,float(ssim),texto='SSIM em referência sintética',origem=ORIGEM)
            return True
        return self.grafo._chamar(escrita)

    def _memoria(self,perfil,excluir):
        def leitura():
            g=self.grafo.g
            raw=g.con.execute("SELECT entrada,nota FROM gep_episodios WHERE origem=? AND entrada LIKE ? AND nota IS NOT NULL ORDER BY rowid DESC LIMIT 192",(ORIGEM,PREFIXO+'%')).fetchall()
            d={a:{} for a in CAMERAS}
            for entrada,nota in raw:
                try:
                    r=json.loads(entrada[len(PREFIXO):])
                    if (r.get('schema')==SCHEMA and r.get('perfil')==perfil and r.get('cena')!=excluir and r.get('camera') in d and _numero(nota) and 0<=nota<=1):
                        d[r['camera']].setdefault(r['cena'],nota)
                except (TypeError,ValueError):
                    continue
            return d
        return self.grafo._chamar(leitura)

    def propor(self,plano,cena,perfil,indice=0,*,camera_bloqueada=True,pastas_permitidas=()):
        plano=deepcopy(plano)
        def rejeitar(motivo):
            return {'status':'abster','motivo':motivo,'plano':plano}
        if not self.opt_in:
            return rejeitar('opt-in desativado')
        if camera_bloqueada is not False:
            return rejeitar('câmera solicitada ou bloqueada pelo editor')
        _ident(cena)
        if perfil not in CONTEXTO or perfil=='indefinido':
            return rejeitar('perfil fora da experiência')
        if type(indice) is not int or not isinstance(plano,dict) or not isinstance(plano.get('cenas'),list) or not 0<=indice<len(plano['cenas']):
            return rejeitar('cena inexistente')
        # A alteração nunca contorna o validador de recursos da base.
        if not pastas_permitidas and any(c.get('imagem') or c.get('cenario') or c.get('ator') or c.get('manequim') or c.get('rosto') for c in plano['cenas'] if isinstance(c,dict)):
            return rejeitar('defina pastas de mídia autorizadas')
        motor.validar(plano,pastas_permitidas)
        try:
            dados=self._memoria(perfil,cena)
        except (RuntimeError,Empty):
            return rejeitar('memória contextual indisponível')
        boto=plano['cenas'][indice].get('camera','fixa')
        if boto not in dados:
            return rejeitar('câmera nativa não coberta pelo replay')
        comuns=set.intersection(*(set(v) for v in dados.values()))
        if len(comuns)<3:
            return rejeitar('poucos replays pareados de cenas distintas')
        notas={k:mean(v[i] for i in sorted(comuns)) for k,v in dados.items()}
        melhor=max(CAMERAS,key=lambda k:notas[k])
        ganhos=[dados[melhor][i]-dados[boto][i] for i in sorted(comuns)]
        if melhor==boto or mean(ganhos)<.025 or min(ganhos)<-.025:
            return rejeitar('sem margem consistente em relação à câmera nativa')
        plano['cenas'][indice]['camera']=melhor
        motor.validar(plano,pastas_permitidas)
        return {'status':'candidato','camera_original':boto,'camera':melhor,'pares':len(comuns),'ganho_ssim_treino':mean(ganhos),'plano':plano}
