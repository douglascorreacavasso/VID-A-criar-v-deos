# -*- coding: utf-8 -*-
"""Galeria numerada do Animar 3D (Claude, 18/11/2026), no padrão das galerias de aval do doug:
- abre no CELULAR: uma pasta só (index.html + v\\ vídeos leves 360 px + o\\ originais reduzidos), caminhos relativos;
  copie a pasta inteira para o celular (ou abra pelo PC) e funciona sem servidor e sem internet;
- 🎤 em cada vídeo: a fala vira texto na anotação (SpeechRecognition; no Android/iPhone sem modo contínuo, com reinício);
  se o navegador negar, avisa para usar o microfone do teclado;
- notas guardadas no aparelho e DENTRO DO PRÓPRIO HTML: 📄 baixa uma cópia da página com as notas embutidas
  (a nota mais recente de cada item vence); 💾 arquivo JSON em Downloads; 📋 copiar com plano B; caixa de texto visível.
Visual suave (regra de conforto visual), texto grande, uma coluna no celular."""
import html
import json
import os
import subprocess
import time

SAIDA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\animar3d'
REL = r'C:\Users\Douglas\Downloads\RELATORIOS_SAIDA_CLAUDE_douglas.cavasso\18NOV_vida_animar3d'
PASTA = os.path.join(REL, 'galeria_celular')
e = html.escape


def _leve(fi, chave):
    """vídeo 360 px e original 480 px dentro da pasta da galeria (só refaz o que mudou)."""
    v = os.path.join(PASTA, 'v', chave + '.mp4')
    o = os.path.join(PASTA, 'o', chave + '.jpg')
    os.makedirs(os.path.dirname(v), exist_ok=True)
    os.makedirs(os.path.dirname(o), exist_ok=True)
    if fi.get('arquivo') and os.path.exists(fi['arquivo']) and (not os.path.exists(v) or os.path.getmtime(v) < os.path.getmtime(fi['arquivo'])):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', fi['arquivo'], '-vf', 'scale=360:-2', '-c:v', 'libx264', '-crf', '28', '-preset', 'veryfast',
                        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', v], capture_output=True, timeout=120)
    if not os.path.exists(o):
        try:
            import cv2
            import numpy as np
            import sys
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from nucleo.animar3d import ler
            img = ler(fi['original'])
            h, w = img.shape[:2]
            s = 480 / max(h, w)
            img = cv2.resize(img, (max(2, int(w * s)), max(2, int(h * s))), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            buf.tofile(o)
        except Exception:
            pass
    return 'v/' + chave + '.mp4', 'o/' + chave + '.jpg'


def gerar():
    os.makedirs(PASTA, exist_ok=True)
    itens = []
    for grupo in ('c43', 'd201'):
        pasta = os.path.join(SAIDA, grupo)
        if not os.path.isdir(pasta):
            continue
        for f in sorted(os.listdir(pasta)):
            if not f.endswith('.json'):
                continue
            try:
                fi = json.load(open(os.path.join(pasta, f), encoding='utf-8'))
            except Exception:
                continue
            chave = f"{grupo}-{fi['numero']:03d}"
            v, o = _leve(fi, chave)
            itens.append({'id': chave, 'grupo': grupo, 'num': fi['numero'], 'nome': fi.get('nome', ''), 'v': v if not fi.get('erro') else '',
                          'o': o, 'roteiro': fi.get('roteiro', ''), 'expl': fi.get('explicacao', ''), 'modo': fi.get('modo', ''),
                          'objetos': fi.get('objetos', 0), 'erro': fi.get('erro', '')})
    dados = json.dumps({'gerado': time.strftime('%d/%m/%Y %H:%M'), 'itens': itens}, ensure_ascii=False).replace('</', '<\\/')
    pagina = PAGINA.replace('__DADOS__', dados)
    destino = os.path.join(PASTA, 'index.html')
    open(destino, 'w', encoding='utf-8').write(pagina)
    # atalho no lugar antigo, para quem já tinha o caminho
    open(os.path.join(REL, 'GALERIA_ANIMAR3D.html'), 'w', encoding='utf-8').write(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=galeria_celular/index.html">'
        '<a href="galeria_celular/index.html">Abrir a galeria do Animar 3D</a>')
    return destino, len(itens)


PAGINA = r'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>VID&A · Animar 3D · avaliar</title><style>
:root{--fundo:#f6f3ef;--cartao:#fff;--borda:#e1d8ce;--txt:#2d2a32;--sub:#6d6575;--real:#e7dcf0}
*{box-sizing:border-box}body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;font-size:17px;background:var(--fundo);color:var(--txt)}
header{position:sticky;top:0;z-index:5;background:#efe9e2;border-bottom:1px solid #d9d0c6;padding:10px 14px}
h1{font-size:19px;margin:0 0 6px}.barra{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
button,select{font-size:16px;padding:8px 12px;border-radius:10px;border:1px solid #bfb2c9;background:var(--real);color:var(--txt)}
#lista{display:grid;grid-template-columns:repeat(auto-fill,minmax(520px,1fr));gap:14px;padding:14px}
.card{background:var(--cartao);border:1px solid var(--borda);border-radius:14px;padding:12px}
.topo{display:flex;gap:10px;align-items:baseline}.num{font-weight:700;background:var(--real);border-radius:8px;padding:2px 10px}
.nome{color:var(--sub);font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.par{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
figure{margin:0}img,video{width:100%;aspect-ratio:1;object-fit:contain;background:#ece6df;border-radius:10px}
figcaption{font-size:14px;color:var(--sub);margin-top:3px}
.notas{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.notas button{padding:6px 11px}.notas button.on{background:#b9d8c2;border-color:#7fb08f}
.anot{display:flex;gap:6px}.anot textarea{flex:1;font-size:16px;padding:8px;border:1px solid #d9d0c6;border-radius:9px;min-height:44px}
.mic.ouvindo{background:#f3c9c9}.pag{display:flex;gap:10px;justify-content:center;align-items:center;padding:6px 0 30px}
#json{width:100%;height:80px;font-family:Consolas,monospace;font-size:12px;margin-top:6px;border:1px solid #d9d0c6;border-radius:8px}
@media (max-width:700px){#lista{grid-template-columns:1fr;padding:8px}h1{font-size:17px}.par{grid-template-columns:1fr 1fr}}
</style></head><body>
<header><h1>VID&amp;A · Animar 3D — cada imagem vira um vídeo com os objetos em profundidade</h1>
<div class="barra"><select id="grupo"><option value="">todas</option><option value="c43">as 43</option><option value="d201">as 201 difíceis</option></select>
<select id="mostra"><option value="">todas as notas</option><option value="sem">ainda sem nota</option><option value="com">já com nota</option></select>
<span id="placar"></span></div>
<div class="barra" style="margin-top:6px"><button id="bSalvar">💾 Salvar avaliações (arquivo)</button>
<button id="bHtml" title="Baixa uma cópia desta página com as suas notas guardadas DENTRO dela">📄 Salvar HTML com as notas</button>
<button id="bCopiar">📋 Copiar</button><span id="msg"></span></div>
<textarea id="json" readonly></textarea></header>
<div id="lista"></div><div class="pag"><button id="pA">◀</button><span id="pg"></span><button id="pP">▶</button></div>
<script id="dados" type="application/json">__DADOS__</script>
<script id="notas-embutidas" type="application/json">{}</script>
<script>
var D=JSON.parse(document.getElementById('dados').textContent),CH='vida_animar3d_notas',AV={},VISTO={},pagina=0,POR=12;
function carregar(){var emb={},loc={};try{var x=JSON.parse(document.getElementById('notas-embutidas').textContent||'{}');emb=x.avaliacoes||{}}catch(e){}
 try{loc=JSON.parse(localStorage.getItem(CH)||'{}')}catch(e){}
 Object.keys(emb).concat(Object.keys(loc)).forEach(function(k){var a=emb[k],b=loc[k];AV[k]=!a?b:!b?a:((b.t||0)>=(a.t||0)?b:a)});
 Object.keys(AV).forEach(function(k){VISTO[k]=JSON.stringify(AV[k])})}
function carimbar(){Object.keys(AV).forEach(function(k){var a=AV[k],t=a.t;delete a.t;var j=JSON.stringify(a);if(j!==VISTO[k]){t=Date.now();VISTO[k]=j}if(t)a.t=t})}
function gravar(){carimbar();try{localStorage.setItem(CH,JSON.stringify(AV))}catch(e){}
 var lista=D.itens.filter(function(i){return AV[i.id]&&(AV[i.id].n!=null||AV[i.id].c)}).map(function(i){var a=AV[i.id];return{item:i.id,nome:i.nome,roteiro:i.roteiro,nota:a.n==null?null:a.n,anotacao:a.c||''}});
 document.getElementById('json').value=JSON.stringify({programa:'VID&A Animar 3D',gravado:new Date().toISOString(),itens:lista},null,1);placar()}
function placar(){var n=0;D.itens.forEach(function(i){if(AV[i.id]&&AV[i.id].n!=null)n++});document.getElementById('placar').textContent=D.itens.length+' vídeos · '+n+' com nota · gerada '+D.gerado}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function cartao(i){var a=AV[i.id]||{},d=document.createElement('div');d.className='card';
 d.innerHTML='<div class="topo"><span class="num">'+i.grupo.toUpperCase()+' · '+String(i.num).padStart(3,'0')+'</span><span class="nome">'+esc(i.nome)+'</span></div>'+
 '<div class="par"><figure><img src="'+esc(i.o)+'" loading="lazy"><figcaption>original</figcaption></figure><figure>'+
 (i.v?'<video src="'+esc(i.v)+'" muted loop playsinline preload="none" controls></video>':'<div style="padding:20px;color:#a33">não saiu: '+esc(i.erro)+'</div>')+
 '<figcaption>'+esc(i.roteiro)+' · '+esc(i.expl)+'</figcaption></figure></div>'+
 '<div class="notas">'+[0,1,2,3,4,5,6,7,8,9,10].map(function(n){return '<button data-n="'+n+'"'+(a.n===n?' class="on"':'')+'>'+n+'</button>'}).join('')+'</div>'+
 '<div class="anot"><textarea placeholder="anotação (o que ficou bom ou ruim)">'+esc(a.c||'')+'</textarea><button class="mic" title="falar a anotação">🎤</button></div>';
 d.querySelectorAll('[data-n]').forEach(function(b){b.onclick=function(){AV[i.id]=AV[i.id]||{};var n=+b.dataset.n;AV[i.id].n=AV[i.id].n===n?null:n;
  d.querySelectorAll('[data-n]').forEach(function(x){x.classList.toggle('on',AV[i.id].n===+x.dataset.n)});gravar()}});
 var inp=d.querySelector('textarea');inp.oninput=function(){AV[i.id]=AV[i.id]||{};AV[i.id].c=inp.value;gravar()};
 var mic=d.querySelector('.mic'),Rec=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Rec){mic.onclick=function(){mic.textContent='🎤 use o microfone do teclado';inp.focus()}}
 else mic.onclick=function(){if(mic._rec){mic._quer=false;mic._rec.stop();return}var rc=new Rec();rc.lang='pt-BR';rc.interimResults=false;
  rc.continuous=!/Android|iPhone|iPad/i.test(navigator.userAgent);mic._rec=rc;mic._quer=true;mic.classList.add('ouvindo');mic.textContent='⏺ ouvindo';
  rc.onresult=function(ev){var t='';for(var k=ev.resultIndex;k<ev.results.length;k++)if(ev.results[k].isFinal)t+=ev.results[k][0].transcript;
   if(t){inp.value=(inp.value?inp.value.replace(/\s+$/,'')+' ':'')+t.trim();AV[i.id]=AV[i.id]||{};AV[i.id].c=inp.value;gravar()}};
  rc.onend=function(){if(mic._quer){try{rc.start();return}catch(e){}}mic._rec=null;mic.classList.remove('ouvindo');mic.textContent='🎤'};
  rc.onerror=function(ev){if(ev.error==='not-allowed'||ev.error==='service-not-allowed'){mic._quer=false;mic.textContent='🎤 sem permissão: use o microfone do teclado'}};
  rc.start()};
 var vid=d.querySelector('video');if(vid&&window.IntersectionObserver){new IntersectionObserver(function(es){es.forEach(function(en){if(en.isIntersecting){vid.play().catch(function(){})}else vid.pause()})},{threshold:.4}).observe(vid)}
 return d}
function mostrar(){var g=document.getElementById('grupo').value,m=document.getElementById('mostra').value;
 var sel=D.itens.filter(function(i){var a=AV[i.id]||{};return(!g||i.grupo===g)&&(!m||(m==='sem'?a.n==null:a.n!=null))});
 var np=Math.max(1,Math.ceil(sel.length/POR));if(pagina>=np)pagina=np-1;var L=document.getElementById('lista');L.innerHTML='';
 sel.slice(pagina*POR,(pagina+1)*POR).forEach(function(i){L.appendChild(cartao(i))});document.getElementById('pg').textContent='página '+(pagina+1)+' de '+np;
 document.getElementById('pA').onclick=function(){if(pagina>0){pagina--;mostrar();scrollTo(0,0)}};document.getElementById('pP').onclick=function(){if(pagina<np-1){pagina++;mostrar();scrollTo(0,0)}};placar()}
document.getElementById('grupo').onchange=document.getElementById('mostra').onchange=function(){pagina=0;mostrar()};
function baixar(nome,txt,tipo){var b=new Blob([txt],{type:tipo}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=nome;document.body.appendChild(a);a.click();a.remove()}
var carimbo=function(){return new Date().toISOString().slice(0,16).replace(/[:T]/g,'-')};
document.getElementById('bSalvar').onclick=function(){gravar();baixar('VIDA_animar3d_avaliacoes_'+carimbo()+'.json',document.getElementById('json').value,'application/json');document.getElementById('msg').textContent='✓ arquivo baixado (pasta Downloads)'};
document.getElementById('bHtml').onclick=function(){gravar();var cl=document.documentElement.cloneNode(true);cl.querySelector('#lista').innerHTML='';cl.querySelector('#json').textContent='';
 cl.querySelector('#notas-embutidas').textContent=JSON.stringify({quando:new Date().toISOString(),avaliacoes:AV}).replace(/</g,'\\u003c');
 baixar('VIDA_animar3d_galeria_com_notas_'+carimbo()+'.html','<!doctype html>\n'+cl.outerHTML,'text/html');
 document.getElementById('msg').textContent='✓ página com as notas baixada: coloque-a na mesma pasta da galeria (junto de v e o)'};
document.getElementById('bCopiar').onclick=function(){var t=document.getElementById('json');gravar();(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).then(function(){document.getElementById('msg').textContent='✓ copiado'},
 function(){t.removeAttribute('readonly');t.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}t.setAttribute('readonly','');document.getElementById('msg').textContent=ok?'✓ copiado (plano B)':'selecione a caixa e copie'})};
carregar();gravar();mostrar();
</script></body></html>'''


if __name__ == '__main__':
    print(gerar())
