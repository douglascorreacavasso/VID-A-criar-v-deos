"""Bancada sintética sem arquivos de mídia e sem acesso ao grafo de produção."""
import json
import math
from statistics import mean
import cv2
import numpy as np
from nucleo import grafo, motor, planejar, receita
from nucleo.camera_contextual import MemoriaContextual, CAMERAS

PERFIS=('estatico','panoramica','aproximacao')
L,A,W,H=112,72,176,90
TS=np.linspace(0,1,9)
def ssim(a,b):
    a,b=(cv2.cvtColor(x,cv2.COLOR_BGR2GRAY).astype('float64') for x in (a,b))
    g=lambda x:cv2.GaussianBlur(x,(11,11),1.5)
    ma,mb=g(a),g(b)
    av,bv,ab=g(a*a)-ma*ma,g(b*b)-mb*mb,g(a*b)-ma*mb
    k1,k2=(.01*255)**2,(.03*255)**2
    return max(0.,min(1.,float(np.mean(((2*ma*mb+k1)*(2*ab+k2))/((ma*ma+mb*mb+k1)*(av+bv+k2))))))

def imagem(seed,reserva):
    rng=np.random.default_rng(seed)
    y,x=np.mgrid[:H,:W]
    if reserva:
        v=np.clip((x*2+y*13)%160+30,0,255).astype('uint8')
    else:
        v=np.clip(110+25*np.sin(x*.16)+40*np.cos(y*.22),0,255).astype('uint8')
    rgb=cv2.merge((v,np.roll(v,17,axis=1),np.roll(v,5,axis=0)))
    for _ in range(14):
        q=tuple(int(n) for n in rng.integers([8,8],[W-8,H-8]));c=tuple(int(n) for n in rng.integers(35,235,3))
        cv2.circle(rgb,q,int(rng.integers(2,11)),c,-1)
    return rgb

def quadro(img,m):
    return cv2.warpAffine(img,m,(L,A),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT101)

def alvo(img,perfil,seed):
    ff=max(L/W,A/H);side=(W*ff-L)/2
    ajuste=((seed%5)-2)*.012
    out=[]
    for t in TS:
        # Movimento de referência independente da função matricial nativa.
        s=t*t*(3-2*t)
        escala=1+(0.14+ajuste)*s if perfil=='aproximacao' else 1
        dx=side*(.79+ajuste)*(1-2*s) if perfil=='panoramica' else 0
        e=ff*escala
        out.append(quadro(img,np.array([[e,0,L/2-e*W/2+dx],[0,e,A/2-e*H/2]])))
    return out

def medir(img,refs,cam):
    return mean(ssim(quadro(img,motor.matriz_camera(cam,float(t),.5,L,A,W,H)),r) for t,r in zip(TS,refs))

def roda():
    g=grafo.Grafo(':memory:')
    try:
        assert g.ok,g.erro
        m=MemoriaContextual(g,True)
        seedtrain=list(range(100,118))
        seedhold=list(range(400,409))
        assert set(seedtrain).isdisjoint(seedhold)
        plano=planejar.planejar('Uma cena curta de demonstração',formato={'largura':L,'altura':A,'fps':12})['plano']
        # Usa contrato real também ao transformar uma receita parametrizada.
        alternativa=receita.plano_da_receita([{'camera':'fixa','transicao':'corte','duracao':3}],[],{'largura':L,'altura':A,'fps':12})
        motor.validar(alternativa)
        assert plano['cenas'][0]['camera']=='zoom_in'
        for j,seed in enumerate(seedtrain):
            p=PERFIS[j%3]
            i=imagem(seed,False);r=alvo(i,p,seed)
            for a in CAMERAS:assert m.observar(f'treino-{seed}',p,a,medir(i,r,a),len(TS))
        before=g.resumo()
        assert before['episodios']==72 and before['avaliados']==72
        assert not m.observar('treino-100','estatico','fixa',0.5,10)
        assert MemoriaContextual(g).propor(plano,'test','panoramica')['status']=='abster'
        assert m.propor(plano,'test','panoramica')['status']=='abster'
        assert m.propor(plano,'test','indefinido',camera_bloqueada=False)['status']=='abster'
        assert m.propor(plano,'test','estatico',camera_bloqueada=False)['status'] in ('candidato','abster')
        frozen=json.dumps(plano,sort_keys=True)
        indicacoes={'estatico':'câmera fixa','panoramica':'câmera panorâmica','aproximacao':'câmera com aproximação'}
        rows=[]
        for j,seed in enumerate(seedhold):
            p=PERFIS[j%3]
            i=imagem(seed,True);r=alvo(i,p,seed)
            q=m.propor(plano,f'reserva-{seed}',p,camera_bloqueada=False)
            n=plano['cenas'][0]['camera'];b=q['plano']['cenas'][0]['camera']
            informado=planejar.planejar('Uma cena curta de demonstração, '+indicacoes[p],formato={'largura':L,'altura':A,'fps':12})['plano']
            c_informada=informado['cenas'][0]['camera']; assert c_informada in CAMERAS
            scores={cam:medir(i,r,cam) for cam in CAMERAS}
            assert q['plano']['formato']==plano['formato'] and q['plano']['cenas'][0]['duracao']==plano['cenas'][0]['duracao']
            rows.append({'seed':seed,'perfil':p,'status':q['status'],'cameraNativa':n,'cameraCandidata':b,
                'nativo':scores[n],'candidato':scores[b],'fixa':scores['fixa'],'nativoInformado':scores[c_informada],'oracleOffline':max(scores.values()),'quadrosPorBraco':len(TS)})
        after=g.resumo()
        assert after['episodios']==before['episodios']
        assert json.dumps(plano,sort_keys=True)==frozen
        print(json.dumps({'schema':'vida-camera-r04-bancada/1','opencv':cv2.__version__,'treino':seedtrain,'reserva':seedhold,
              'episodiosGEP':after['episodios'],'arestasGEP':after['arestas'],'quadrosPorBracoNaReserva':sum(r['quadrosPorBraco'] for r in rows),
              'abstencoes':sum(r['status']=='abster' for r in rows),'medias':{k:mean(r[k] for r in rows) for k in ('nativo','candidato','fixa','nativoInformado','oracleOffline')},'rows':rows},
              ensure_ascii=False,indent=2))
    finally:
        g.fechar();g.join(timeout=4)

if __name__=='__main__':
    roda()
