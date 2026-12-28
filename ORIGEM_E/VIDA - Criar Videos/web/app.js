// VID&A · interface (Claude, 16/11/2026). Tudo o que vem de fora (pedidos do corpus, nomes de arquivo) passa por esc().
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const arq = c => '/arquivo?c=' + encodeURIComponent(c);
const CAMS = {fixa: 'câmera parada', zoom_in: 'aproximar', zoom_out: 'afastar', pan: 'panorâmica →', pan_esq: 'panorâmica ←', tilt: 'inclinar ↓', tilt_baixo: 'inclinar ↑', orbita: 'girar em volta', travelling: 'acompanhar', na_mao: 'câmera na mão', aerea: 'vista de cima'};
const TRANS = {corte: 'corte seco', dissolver: 'dissolver', fade_preto: 'passar pelo preto', flash: 'clarão', cortina: 'lâmina esconde a troca', giro: 'chicote', deslizar: 'deslizar', match_cut: 'transformação'};
const SFX = {clique: 'clique', whoosh: 'whoosh nas transições', batida: 'batida', zumbido: 'zumbido', ambiente: 'ambiente', sino: 'sino'};
const DEFEITOS = ['tremido demais', 'corte no lugar errado', 'transição falsa', 'cor errada', 'texto ilegível', 'lento demais', 'rápido demais', 'foto esticada', 'borda aparecendo', 'sem graça', 'som ruim'];
const PAPEIS = {identidade: 'rosto/identidade', estilo: 'roupa/estilo', cenario: 'cenário', objeto: 'objeto', movimento: 'movimento', musica: 'música', referencia: 'referência', primeiro_quadro: '1º quadro', ultimo_quadro: 'último quadro'};

const E = {  // estado da sessão
  tela: 'inicio', plano: null, planoInfo: null, fotosSel: [], importados: [], corpus: [], corpusSel: null, estudo: null,
  ultimoResultado: null, trabalhos: {}, estado: null, cenaSel: 0, pedido: '', referencia: '', modo: 'do_zero'
};
try { const s = JSON.parse(localStorage.getItem('vida_sessao') || '{}'); Object.assign(E, {plano: s.plano || null, fotosSel: s.fotosSel || [], pedido: s.pedido || ''}); } catch (e) {}
function guardar() { try { localStorage.setItem('vida_sessao', JSON.stringify({plano: E.plano, fotosSel: E.fotosSel, pedido: E.pedido})); } catch (e) {} }

async function api(rota, corpo) {
  const op = corpo === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)};
  const r = await fetch(rota, op);
  let j; try { j = await r.json(); } catch (e) { throw new Error('resposta inválida do servidor (' + r.status + ')'); }
  if (!r.ok || j.ok === false) throw new Error(j.erro || ('erro ' + r.status));
  return j;
}
let avisoT;
function aviso(txt, erro = false) {
  const a = $('#aviso'); a.textContent = txt; a.className = 'aviso-flutuante' + (erro ? ' erro' : ''); a.hidden = false;
  clearTimeout(avisoT); avisoT = setTimeout(() => a.hidden = true, erro ? 9000 : 5000);
}
const tentar = fn => async (...a) => { try { return await fn(...a); } catch (e) { aviso(e.message, true); } };

// ------------------------------------------------------------------ navegação
function ir(tela) {
  E.tela = tela;
  $$('#fita .b').forEach(b => b.classList.toggle('on', b.dataset.tela === tela));
  const c = $('#corpo'); c.innerHTML = '';
  (TELAS[tela] || TELAS.inicio)(c);
  c.querySelectorAll('[data-ico]').forEach(e => { if (!e.querySelector('svg')) e.insertAdjacentHTML('afterbegin', ico(e.dataset.ico, +e.dataset.t || 16)); });
}
$$('#fita .b').forEach(b => b.onclick = () => ir(b.dataset.tela));
document.addEventListener('keydown', e => { if (e.key === 'F1') { e.preventDefault(); ir('ajuda'); } });

// ------------------------------------------------------------------ trabalhos (fila)
async function acompanhar(tid, aoTerminar) {
  E.trabalhos[tid] = {id: tid, estado: 'na_fila', progresso: 0};
  for (;;) {
    await new Promise(r => setTimeout(r, 900));
    let t; try { t = (await api('/api/trabalho?id=' + tid)).trabalho; } catch (e) { return; }
    E.trabalhos[tid] = t;
    $$(`[data-prog="${tid}"]`).forEach(el => el.style.width = Math.round(t.progresso * 100) + '%');
    $$(`[data-est="${tid}"]`).forEach(el => el.textContent = estadoTxt(t));
    if (['pronto', 'erro', 'cancelado'].includes(t.estado)) {
      if (t.estado === 'erro') aviso('O trabalho falhou: ' + t.erro, true);
      if (t.estado === 'pronto' && aoTerminar) aoTerminar(t.resultado, t);
      atualizarStatus();
      return t;
    }
  }
}
const estadoTxt = t => ({na_fila: 'na fila', rodando: 'fazendo ' + Math.round(t.progresso * 100) + '%', pronto: 'pronto', erro: 'falhou', cancelado: 'cancelado'}[t.estado] || t.estado);

async function criar(plano, qualidade, modo, entrada, referencia) {
  const p = JSON.parse(JSON.stringify(plano)); p.qualidade = qualidade;
  const r = await api('/api/criar', {plano: p, modo, entrada: entrada || E.pedido, titulo: (qualidade === 'final' ? 'final ' : 'prévia ') + modo, referencia: referencia || E.referencia});
  aviso(qualidade === 'final' ? 'Vídeo final na fila. Acompanhe em Exportar e fila.' : 'Prévia (480p) na fila…');
  acompanhar(r.trabalho, (res, t) => {
    E.ultimoResultado = res;
    if (t.aviso) aviso(t.aviso);
    if (E.tela === 'editar' || E.tela === 'resultado' || E.tela === 'exportar') ir('resultado');
    else aviso('Pronto: saída nº ' + res.numero + '. Veja em Exportar e fila.');
  });
  return r.trabalho;
}

// 26/11 (Claude): movimento de verdade. Grafo primeiro; se o grafo ainda não sabe o efeito, o modelo aberto Wan2.2 faz.
async function gerarModelo(pedido, imagem, formato) {
  const corpo = {pedido: pedido || '', imagem: imagem || null};
  if (formato) corpo.formato = formato;
  const r = await api('/api/gerar_modelo', corpo);
  const d = r.decisao || {};
  aviso((d.caminho === 'grafo' ? 'O grafo já sabe este efeito e vai fazer sozinho. ' : 'Na fila com o modelo aberto (Wan2.2): alguns minutos, espera a vaga pesada. ') + (d.motivo || ''));
  acompanhar(r.trabalho, res => {
    E.ultimoResultado = res;
    aviso('Pronto: saída nº ' + res.numero + (res.fonte === 'fonte_grafo_vida' ? ' (feita pelo grafo)' : ' (feita pelo modelo; o grafo guardou a receita)') + '. Dê a nota em Avaliar.');
    if (E.tela === 'inicio' || E.tela === 'resultado') ir('resultado');
  });
}

// ------------------------------------------------------------------ status de baixo
async function atualizarStatus() {
  try {
    const s = await api('/api/estado'); E.estado = s;
    const h = s.hardware;
    $('#st-hw').textContent = `Processador ${h.nucleos} núcleos · RAM livre ${h.ram_livre_gb} de ${h.ram_total_gb} GB · ` +
      (h.placa ? `placa ${h.placa.nome} ${h.placa.mem_usada_mb}/${h.placa.mem_total_mb} MB${h.nvenc ? '' : ' (codificação na placa indisponível)'}` : 'sem placa de vídeo: tudo no processador');
    $('#st-grafo').textContent = s.grafo.ok ? `Grafo: ${s.criatividade.receitas_aprendidas} receitas na criatividade` : 'grafo indisponível';
    $('#st-fila').textContent = s.fila ? `${s.fila} trabalho(s) na fila` : 'fila vazia';
    if (h.avisos && h.avisos.length) $('#st-hw').textContent += ' · ⚠ ' + h.avisos[0];
  } catch (e) { $('#st-hw').textContent = 'servidor do VID&A não respondeu'; }
}
setInterval(atualizarStatus, 15000);

// ------------------------------------------------------------------ peças de tela
function seletor(dic, val, attrs = '') { return `<select ${attrs}>${Object.entries(dic).map(([k, v]) => `<option value="${k}"${k === val ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`; }
function nomeArq(c) { return String(c || '').split(/[\\/]/).pop(); }
function planoVazio() { return {formato: {largura: 720, altura: 1280, fps: 24}, cenas: [], som: {sfx: ['whoosh']}, qualidade: 'previa'}; }

function desenharCenas(el, editar = true) {
  if (!E.plano || !E.plano.cenas.length) { el.innerHTML = '<div class="vazio">Sem cenas ainda. Diga o que quer no pedido e clique em Fazer, ou escolha fotos em Importar.</div>'; return; }
  el.innerHTML = '<div class="cenas">' + E.plano.cenas.map((c, i) => `
    <div class="cena${i === E.cenaSel ? ' sel' : ''}" data-i="${i}" style="${i === E.cenaSel ? 'border-color:var(--a)' : ''}">
      <div class="im" style="background-image:${c.imagem ? `url('${arq(c.imagem)}')` : 'linear-gradient(135deg,' + esc(c.fundo || '#222') + ',#000)'}${c.cenario ? `, url('${arq(c.cenario)}')` : ''};background-size:${c.cenario ? '45% auto, cover' : 'cover'};background-position:center"><b>${i + 1}</b></div>
      ${editar ? `<label>duração <input type="number" min="0.2" max="60" step="0.1" value="${c.duracao}" data-k="duracao"></label>
      ${seletor(CAMS, c.camera, 'data-k="camera"')}
      ${i ? seletor(TRANS, c.transicao, 'data-k="transicao"') : '<div class="peq">abre o vídeo</div>'}
      <input placeholder="texto na tela (opcional)" value="${esc(c.texto || '')}" data-k="texto" maxlength="160">
      <label><input type="checkbox" data-k="paralaxe"${c.paralaxe ? ' checked' : ''}> profundidade 2,5D</label>
      <button class="x" data-del="${i}">✕ tirar cena</button>` : `<div class="peq">${c.duracao}s · ${esc(CAMS[c.camera] || c.camera)}${i ? ' · ' + esc(TRANS[c.transicao] || c.transicao) : ''}</div>`}
    </div>`).join('') + '</div>';
  if (!editar) return;
  el.querySelectorAll('.cena').forEach(div => {
    const i = +div.dataset.i;
    div.onclick = ev => { if (ev.target.tagName === 'DIV' || ev.target.tagName === 'B') { E.cenaSel = i; desenharCenas(el, editar); } };
    div.querySelectorAll('[data-k]').forEach(inp => inp.onchange = () => {
      const k = inp.dataset.k; let v = inp.type === 'checkbox' ? inp.checked : inp.value;
      if (k === 'duracao') v = Math.max(0.2, Math.min(60, parseFloat(v) || 3));
      E.plano.cenas[i][k] = v; guardar(); atualizarResumoPlano();
    });
  });
  el.querySelectorAll('[data-del]').forEach(b => b.onclick = ev => { ev.stopPropagation(); E.plano.cenas.splice(+b.dataset.del, 1); if (E.plano.cenas[0]) E.plano.cenas[0].transicao = 'corte'; guardar(); desenharCenas(el, editar); atualizarResumoPlano(); });
}
function atualizarResumoPlano() {
  const el = $('#resumo-plano'); if (!el || !E.plano) return;
  const dur = E.plano.cenas.reduce((a, c) => a + (+c.duracao || 0), 0);
  el.textContent = `${E.plano.cenas.length} cenas · ${dur.toFixed(1)} s · ${E.plano.formato.largura}×${E.plano.formato.altura} · ${E.plano.formato.fps} qps · som: ${(E.plano.som.sfx || []).map(s => SFX[s] || s).join(', ') || 'nenhum'}`;
}

// ------------------------------------------------------------------ TELAS
const TELAS = {};

TELAS.inicio = c => {
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col">
    <h3 class="t" data-ico="chat">Diga o que você quer (modo do zero)</h3>
    <div class="pedido"><textarea id="ped" placeholder='ex.: 15 segundos vertical com as minhas 3 fotos, zoom lento, transição de lâmina, tom quente, texto "Promoção de hoje"'>${esc(E.pedido)}</textarea>
    <button class="btn" id="fazer" data-ico="raio">Fazer</button></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin:6px 0"><button class="btn s" id="fazer-modelo" data-ico="estrela">Movimento real (o pedido vira vídeo)</button>
    <button class="btn s" id="animar-foto" data-ico="camera">Animar a 1ª foto escolhida</button>
    <select id="fmt-modelo" title="tamanho"><option value="deitado">deitado 832×480</option><option value="em_pe">em pé 480×832</option><option value="quadrado">quadrado 640×640</option><option value="720p_deitado">720p deitado (lento)</option><option value="720p_em_pe">720p em pé (lento)</option></select></div>
    <div class="peq">O VID&amp;A mostra o plano antes de rodar. Fotos escolhidas em Importar: <b id="nfotos">${E.fotosSel.length}</b>. Movimento real: o grafo faz se já aprendeu o efeito; senão o modelo aberto Wan2.2 faz (alguns minutos, espera a vaga pesada) e o grafo aprende com o resultado.</div>
    <h3 class="t" data-ico="estrela">Ou comece por um dos 3 modos (iguais aos do CIS)</h3>
    <div class="cards3">
      <div class="cartao" data-ir="replicar"><h4><span class="ico-g" data-ico="olho"></span>Réplica</h4><div class="sub">Escolha um vídeo do PixVerse (ou outro estudado). O VID&amp;A lê o pedido, mede o vídeo e refaz a receita com as suas fotos.</div><span class="tag rosa">PixVerse → receita → suas fotos</span></div>
      <div class="cartao" data-ir="clonar"><h4><span class="ico-g" data-ico="camera"></span>Clonar por vídeo/imagem</h4><div class="sub">Importe um vídeo seu de referência: o VID&amp;A mede cortes, câmera, cor e ritmo e aplica nas suas fotos.</div><span class="tag rosa">mede o efeito, não copia código</span></div>
      <div class="cartao" data-ir="editar"><h4><span class="ico-g" data-ico="mao"></span>Do zero</h4><div class="sub">Você aponta (pedido curto e fotos), o VID&amp;A pergunta o que falta e monta por baixo, com a criatividade do Nerael separada.</div><span class="tag rosa">plano → prévia → nota</span></div>
    </div>
    <h3 class="t" data-ico="video">Últimos vídeos criados</h3><div id="recentes" class="grade-thumbs"><div class="vazio">carregando…</div></div>
  </section>
  <aside class="vidro col">
    <h3 class="t" data-ico="lista">Fila de trabalhos (um por vez)</h3><div id="fila-mini"></div>
    <button class="btn s p" data-ir="exportar">Abrir a fila</button>
    <h3 class="t" data-ico="grafo">O que o grafo aprendeu</h3><div id="grafo-mini" class="cx">…</div>
    <button class="btn s p" data-ir="grafo">Ver o grafo</button>
    <h3 class="t" data-ico="chip">O PC agora</h3><div id="hw-mini" class="cx">…</div>
  </aside></div>`;
  $('#ped').oninput = e => { E.pedido = e.target.value; guardar(); };
  $('#fazer').onclick = tentar(async () => { await fazerPlano($('#ped').value); ir('editar'); });
  $('#fazer-modelo').onclick = tentar(() => gerarModelo($('#ped').value, null, $('#fmt-modelo').value));
  $('#animar-foto').onclick = tentar(() => { if (!E.fotosSel.length) return aviso('Escolha uma foto em Importar primeiro.', true); return gerarModelo($('#ped').value, E.fotosSel[0], null); });
  c.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => { if (b.dataset.ir === 'clonar') { E.modo = 'clonar'; ir('replicar'); setTimeout(() => $('#aba-clonar')?.click(), 50); } else ir(b.dataset.ir); });
  (async () => {
    try {
      const s = (await api('/api/saidas')).saidas.slice(0, 8);
      $('#recentes').innerHTML = s.length ? s.map(x => `<div class="thumb" data-n="${x.numero}"><video src="${arq(x.arquivo)}#t=0.5" muted preload="metadata"></video><span class="num">${x.numero}</span><span class="rot">${esc(x.modo || '')} · ${x.nota == null ? 'sem nota' : 'nota ' + x.nota}</span></div>`).join('') : '<div class="vazio">Nenhum vídeo ainda.</div>';
      $$('#recentes .thumb').forEach(t => t.onclick = () => { E.ultimoResultado = s.find(x => x.numero == t.dataset.n); ir('resultado'); });
    } catch (e) { $('#recentes').innerHTML = '<div class="vazio">' + esc(e.message) + '</div>'; }
    try {
      const f = (await api('/api/fila')).fila.slice(0, 4);
      $('#fila-mini').innerHTML = f.length ? f.map(t => `<div class="item-fila"><b>${esc(t.titulo)}</b><span class="tag" data-est="${t.id}">${esc(estadoTxt(t))}</span><div class="barra-prog" style="grid-column:1/3"><i data-prog="${t.id}" style="width:${Math.round(t.progresso * 100)}%"></i></div></div>`).join('') : '<div class="vazio">fila vazia</div>';
    } catch (e) {}
    try {
      const g = await api('/api/grafo');
      const r = g.resumo || {};
      $('#grafo-mini').innerHTML = g.ok ? `<b>${r.nos}</b> nós · <b>${r.arestas}</b> ligações · <b>${r.episodios}</b> vídeos feitos · <b>${r.avaliados}</b> com nota<br><span class="peq">${g.criatividade.receitas_aprendidas} receitas medidas do corpus alimentam a criatividade (${g.criatividade.pecas_conhecidas} peças).</span>` : esc(r.erro || 'grafo indisponível');
    } catch (e) {}
    await atualizarStatus();
    const h = E.estado?.hardware; if (h) $('#hw-mini').innerHTML = `RAM livre <b>${h.ram_livre_gb} GB</b> · ${h.placa ? 'placa <b>' + esc(h.placa.nome) + '</b> (' + h.placa.uso_pct + '% em uso)' : 'sem placa'}<br>${(h.avisos || []).map(a => '<span class="alerta">⚠ ' + esc(a) + '</span>').join('<br>') || '<span class="ok">tudo certo para criar</span>'}<br><span class="peq">vaga pesada: ${E.estado.vaga_pesada.livre ? 'livre' : 'ocupada por ' + esc(E.estado.vaga_pesada.dono)}</span>`;
  })();
};

async function fazerPlano(pedido) {
  E.pedido = pedido;
  const r = await api('/api/planejar', {pedido, fotos: E.fotosSel});
  E.plano = r.plano; E.planoInfo = r; E.cenaSel = 0; E.referencia = ''; E.modo = 'do_zero'; guardar();
  return r;
}

TELAS.importar = c => {
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col">
    <h3 class="t" data-ico="pasta">Importar fotos, vídeos e sons</h3>
    <div class="dropzone" id="dz">Arraste aqui ou <b>clique para escolher</b> (fotos, vídeos de referência, música sua)<input type="file" id="arqs" multiple accept="image/*,video/*,audio/*" hidden></div>
    <div class="linha"><span class="sub">Origem do arquivo:</span><select id="origem"><option>meu, posso usar</option><option>autorizado pelo dono</option><option>só para estudo (não publicar)</option></select><span class="peq">sem origem marcada o arquivo fica só para estudo</span></div>
    <div id="envio"></div>
    <h3 class="t" data-ico="imagem">Arquivos importados · clique nas fotos para escolher (a ordem do clique é a ordem das cenas)</h3>
    <div id="lista-imp" class="grade-thumbs"></div>
  </section>
  <aside class="vidro col">
    <h3 class="t" data-ico="lista">Fotos escolhidas</h3><div id="sel-fotos"></div>
    <button class="btn" id="usar" data-ico="camada">Montar o plano com elas</button>
    <button class="btn s p" id="limpar">Limpar escolha</button>
    <div class="cx"><div class="t">Vídeo importado</div>Um vídeo importado serve de referência: em <b>Replicar → Clonar de um vídeo meu</b> o VID&amp;A mede e copia o efeito.</div>
  </aside></div>`;
  const dz = $('#dz'), inp = $('#arqs');
  dz.onclick = () => inp.click();
  dz.ondragover = e => { e.preventDefault(); dz.classList.add('sobre'); };
  dz.ondragleave = () => dz.classList.remove('sobre');
  dz.ondrop = e => { e.preventDefault(); dz.classList.remove('sobre'); enviar([...e.dataTransfer.files]); };
  inp.onchange = () => enviar([...inp.files]);
  async function enviar(fs) {
    for (const f of fs) {
      const lin = document.createElement('div'); lin.className = 'peq'; lin.textContent = 'enviando ' + f.name + '…'; $('#envio').prepend(lin);
      try {
        const r = await fetch('/api/importar', {method: 'POST', headers: {'X-Nome': encodeURIComponent(f.name), 'X-Origem': $('#origem').value}, body: f});
        const j = await r.json(); if (!j.ok) throw new Error(j.erro);
        lin.textContent = '✓ ' + j.nome + (j.largura ? ` (${j.largura}×${j.altura})` : '');
        if (j.tipo === 'imagem') E.fotosSel.push(j.caminho);
      } catch (e) { lin.textContent = '✕ ' + f.name + ': ' + e.message; lin.className = 'peq erro'; }
    }
    guardar(); carregar();
  }
  async function carregar() {
    const r = await api('/api/importados'); E.importados = r.arquivos;
    $('#lista-imp').innerHTML = r.arquivos.length ? r.arquivos.map(a => {
      const k = E.fotosSel.indexOf(a.caminho);
      return `<div class="thumb${k >= 0 ? ' sel' : ''}" data-c="${esc(a.caminho)}" data-t="${a.tipo}">${a.tipo === 'imagem' ? `<img src="${arq(a.caminho)}" loading="lazy">` : a.tipo === 'video' ? `<video src="${arq(a.caminho)}#t=0.5" muted preload="metadata"></video>` : '<div style="display:grid;place-items:center;height:100%">♪</div>'}${k >= 0 ? `<span class="num">${k + 1}</span>` : ''}<span class="rot">${esc(a.nome)}</span></div>`;
    }).join('') : '<div class="vazio">Nada importado ainda.</div>';
    $$('#lista-imp .thumb').forEach(t => t.onclick = () => {
      if (t.dataset.t !== 'imagem') return aviso('Vídeos e sons não entram como cena: use o vídeo em Replicar (clonar) e o som em Configurar som do plano.');
      const k = E.fotosSel.indexOf(t.dataset.c); if (k >= 0) E.fotosSel.splice(k, 1); else E.fotosSel.push(t.dataset.c); guardar(); carregar();
    });
    $('#sel-fotos').innerHTML = E.fotosSel.length ? '<div class="grade-thumbs">' + E.fotosSel.map((f, i) => `<div class="thumb"><img src="${arq(f)}"><span class="num">${i + 1}</span></div>`).join('') + '</div>' : '<div class="vazio">nenhuma foto escolhida</div>';
  }
  $('#usar').onclick = tentar(async () => { if (!E.fotosSel.length) return aviso('Escolha pelo menos uma foto.', true); await fazerPlano(E.pedido || `${E.fotosSel.length} fotos`); ir('editar'); });
  $('#limpar').onclick = () => { E.fotosSel = []; guardar(); carregar(); };
  carregar().catch(e => aviso(e.message, true));
};

TELAS.editar = c => {
  if (!E.plano) E.plano = planoVazio();
  const info = E.planoInfo;
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col">
    <div class="pedido"><textarea id="ped2" placeholder="diga o que quer; ex.: corta em 4 cenas de 3 s, zoom lento, dissolver, som de whoosh">${esc(E.pedido)}</textarea>
      <div style="display:flex;flex-direction:column;gap:6px"><button class="btn" id="refazer" data-ico="raio">Fazer</button><button class="btn s p" data-ir="receita">Receita</button></div></div>
    <div class="cx" id="plano-antes">${info ? `<b>Plano antes de rodar:</b> ${esc(info.resumo)}${info.assumido?.length ? '<br><span class="alerta">Assumi: ' + info.assumido.map(esc).join(' · ') + '</span>' : ''}${info.perguntas?.length ? '<br><span class="alerta">Pergunta: ' + info.perguntas.map(esc).join(' · ') + '</span>' : ''}` : (E.referencia ? '<b>Plano da réplica de ' + esc(E.referencia) + '</b>' : 'Plano montado à mão.')}</div>
    <div class="linha"><span id="resumo-plano" class="sub"></span><span style="margin-left:auto"></span>
      ${seletor({'720x1280': 'vertical 9:16', '1280x720': 'horizontal 16:9', '720x720': 'quadrado 1:1', '720x960': '3:4', '1080x1920': 'vertical 1080p'}, E.plano.formato.largura + 'x' + E.plano.formato.altura, 'id="fmt"')}
      <button class="btn s p" id="nova-cena">+ cena</button></div>
    <div id="cenas"></div>
    <h3 class="t" data-ico="musica">Som (sintetizado aqui, sem música de terceiros)</h3>
    <div class="chips" id="sfx">${Object.entries(SFX).map(([k, v]) => `<span class="chip${(E.plano.som.sfx || []).includes(k) ? ' on' : ''}" data-s="${k}">${esc(v)}</span>`).join('')}</div>
    <div class="linha"><span class="sub">Música sua (importada):</span><select id="musica"><option value="">nenhuma</option></select></div>
    <h3 class="t" data-ico="imagem">Cenário fixo (a figura de cada foto é recortada e colocada nele, como no "fusion" do PixVerse)</h3>
    <div class="linha"><select id="cenario"><option value="">sem cenário (a foto inteira)</option></select><span class="peq">recorte por GrabCut, sem modelo</span></div>
  </section>
  <aside class="vidro col">
    <h3 class="t" data-ico="play">Criar</h3>
    <button class="btn" id="previa" data-ico="play">Prévia 480p (rápida)</button>
    <button class="btn s" id="final" data-ico="salvar">Vídeo final (resolução cheia)</button>
    <button class="btn s" id="variar" data-ico="estrela">4 variações da criatividade</button>
    <div id="variacoes"></div>
    <div class="cx"><div class="t">Como funciona</div>O VID&amp;A anima as suas fotos com câmera, profundidade 2,5D, transições, cor, texto e som feitos aqui, sem modelo de fora. A placa de vídeo só acelera a gravação; sem ela tudo funciona no processador.</div>
    <button class="btn s p" data-ir="efeitos" data-ico="pincel">Efeitos e cor</button>
    <button class="btn s p" data-ir="avaliar" data-ico="alvo">Avaliar às cegas</button>
  </aside></div>`;
  desenharCenas($('#cenas')); atualizarResumoPlano();
  c.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
  $('#ped2').oninput = e => { E.pedido = e.target.value; guardar(); };
  $('#refazer').onclick = tentar(async () => { await fazerPlano($('#ped2').value); ir('editar'); });
  $('#fmt').onchange = e => { const [l, a] = e.target.value.split('x').map(Number); E.plano.formato.largura = l; E.plano.formato.altura = a; guardar(); atualizarResumoPlano(); };
  $('#nova-cena').onclick = () => { E.plano.cenas.push({imagem: E.fotosSel[E.plano.cenas.length % Math.max(1, E.fotosSel.length)] || null, duracao: 3, camera: 'zoom_in', transicao: E.plano.cenas.length ? 'dissolver' : 'corte', trans_dur: 0.45, texto: '', fundo: '#3b0716'}); guardar(); desenharCenas($('#cenas')); atualizarResumoPlano(); };
  $$('#sfx .chip').forEach(ch => ch.onclick = () => { const s = E.plano.som.sfx = E.plano.som.sfx || []; const k = s.indexOf(ch.dataset.s); k >= 0 ? s.splice(k, 1) : s.push(ch.dataset.s); ch.classList.toggle('on'); guardar(); atualizarResumoPlano(); });
  api('/api/importados').then(r => { const sel = $('#musica'); r.arquivos.filter(a => a.tipo === 'som').forEach(a => sel.insertAdjacentHTML('beforeend', `<option value="${esc(a.caminho)}"${E.plano.som.musica === a.caminho ? ' selected' : ''}>${esc(a.nome)}</option>`)); sel.onchange = () => { E.plano.som.musica = sel.value || null; guardar(); }; }).catch(() => {});
  api('/api/importados').then(r => {
    const sel = $('#cenario'); const atual = (E.plano.cenas.find(c => c.cenario) || {}).cenario;
    r.arquivos.filter(a => a.tipo === 'imagem').forEach(a => sel.insertAdjacentHTML('beforeend', `<option value="${esc(a.caminho)}"${atual === a.caminho ? ' selected' : ''}>${esc(a.nome)}</option>`));
    if (atual && ![...sel.options].some(o => o.value === atual)) sel.insertAdjacentHTML('beforeend', `<option value="${esc(atual)}" selected>${esc(nomeArq(atual))} (da referência)</option>`);
    sel.onchange = () => { E.plano.cenas.forEach(c => { if (sel.value && c.imagem !== sel.value) c.cenario = sel.value; else delete c.cenario; }); guardar(); desenharCenas($('#cenas')); };
  }).catch(() => {});
  $('#previa').onclick = tentar(() => criar(E.plano, 'previa', E.modo || 'do_zero'));
  $('#final').onclick = tentar(() => criar(E.plano, 'final', E.modo || 'do_zero'));
  $('#variar').onclick = tentar(async () => {
    const r = await api('/api/variacoes', {plano: E.plano, n: 4});
    $('#variacoes').innerHTML = r.variacoes.length ? r.variacoes.map((v, i) => `<div class="item-fila"><span><b>Variação ${i + 1} · ${esc(v.tipo || "criatividade")}</b> · novidade ${v.novidade}<br><span class="peq">${v.pecas.map(p => esc(CAMS[p.camera] || p.camera)).join(' → ')}</span></span><button class="btn s p" data-v="${i}">usar</button></div>`).join('') + '<div class="peq">Hipóteses do gerador conhecido; CAIN R24 completa as alternativas que faltarem. Só viram peso no grafo depois da sua nota.</div>' : '<div class="vazio">A criatividade ainda não tem receitas estudadas suficientes.</div>';
    $$('#variacoes [data-v]').forEach(b => b.onclick = () => { E.plano = r.variacoes[+b.dataset.v].plano; E.modo = 'variacao'; guardar(); ir('editar'); aviso('Variação aplicada. Faça a prévia para ver.'); });
  });
};

TELAS.efeitos = c => {
  if (!E.plano) E.plano = planoVazio();
  const cs = E.plano.cenas;
  const alvo = () => $('#alvo').value === 'todas' ? cs : [cs[E.cenaSel]].filter(Boolean);
  const v = k => ((cs[E.cenaSel] || {}).cor || {})[k] || 0;
  const CTRL = {temperatura: ['frio', 'quente'], contraste: ['suave', 'forte'], saturacao: ['sem cor', 'vibrante'], brilho: ['escuro', 'claro'], vinheta: ['sem', 'bordas escuras'], grao: ['limpo', 'granulado']};
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col">
    <h3 class="t" data-ico="pincel">Efeitos e cor · regras de cor feitas aqui (sem filtro de fora)</h3>
    <div class="linha"><span class="sub">Aplicar em</span><select id="alvo"><option value="cena">só na cena ${E.cenaSel + 1}</option><option value="todas">em todas as cenas</option></select></div>
    ${Object.entries(CTRL).map(([k, [a, b]]) => `<div class="ctrl-p"><b>${k[0].toUpperCase() + k.slice(1)}</b> <span class="peq" id="v-${k}">${v(k).toFixed(2)}</span><input type="range" min="${k === 'vinheta' || k === 'grao' ? 0 : -1}" max="1" step="0.05" value="${v(k)}" data-k="${k}" style="width:100%"><div class="e"><span>${a}</span><span>${b}</span></div></div>`).join('')}
    <h3 class="t" data-ico="estrela">Prontos</h3>
    <div class="chips">${['quente', 'frio', 'vintage', 'cinema', 'terror', 'sonho', 'preto e branco', 'vibrante'].map(p => `<span class="chip" data-p="${p}">${p}</span>`).join('')}<span class="chip" data-p="zerar">zerar</span></div>
  </section>
  <aside class="vidro col"><h3 class="t" data-ico="camada">Cenas</h3><div id="cenas-ef"></div><button class="btn" id="prev-ef" data-ico="play">Prévia 480p</button><button class="btn s p" data-ir="editar">Voltar à edição</button></aside></div>`;
  const PRONTOS = {quente: {temperatura: .45}, frio: {temperatura: -.45}, vintage: {temperatura: .3, saturacao: -.35, grao: .4, vinheta: .5}, cinema: {contraste: .2, vinheta: .35},
    terror: {saturacao: -.4, brilho: -.2, vinheta: .7, temperatura: -.2}, sonho: {brilho: .1, contraste: -.2, saturacao: -.1}, 'preto e branco': {saturacao: -1, contraste: .2}, vibrante: {saturacao: .4, contraste: .15}, zerar: null};
  $$('input[type=range]', c).forEach(r => r.oninput = () => { alvo().forEach(x => { x.cor = x.cor || {}; x.cor[r.dataset.k] = +r.value; }); $('#v-' + r.dataset.k).textContent = (+r.value).toFixed(2); guardar(); });
  $$('[data-p]', c).forEach(p => p.onclick = () => { alvo().forEach(x => x.cor = PRONTOS[p.dataset.p] ? {...PRONTOS[p.dataset.p]} : {}); guardar(); ir('efeitos'); });
  desenharCenas($('#cenas-ef'), false);
  $$('#cenas-ef .cena').forEach(d => d.onclick = () => { E.cenaSel = +d.dataset.i; ir('efeitos'); });
  $('#prev-ef').onclick = tentar(() => criar(E.plano, 'previa', 'efeitos'));
  c.querySelector('[data-ir]').onclick = () => ir('editar');
};

TELAS.animar = c => {
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col">
    <h3 class="t" data-ico="estrela">Animar fotos (a forma de "criar" desta versão)</h3>
    <div class="balao">O VID&amp;A não inventa movimento de pessoa (isso exigiria um modelo gerador grande). Ele anima a foto: separa a figura do fundo (GrabCut, sem rede), move as camadas em velocidades diferentes (profundidade 2,5D) e anda com a câmera com curva suave.</div>
    <div class="cards3">
      <div class="cartao" data-a="kenburns"><h4>Ken Burns suave</h4><div class="sub">aproxima e afasta devagar, alternando</div></div>
      <div class="cartao" data-a="profundidade"><h4>Profundidade 2,5D</h4><div class="sub">figura na frente, fundo andando atrás</div></div>
      <div class="cartao" data-a="nervoso"><h4>Câmera na mão + cortes</h4><div class="sub">ritmo de clipe, 1,2 s por cena, clarão</div></div>
      <div class="cartao" data-a="lamina"><h4>Desfile com lâmina</h4><div class="sub">câmera parada de cima, uma lâmina passa e troca o look (como o vídeo do ventilador)</div></div>
      <div class="cartao" data-a="orbita"><h4>Girar em volta</h4><div class="sub">giro leve com aproximação, transições de chicote</div></div>
      <div class="cartao" data-a="slideshow"><h4>Álbum com texto</h4><div class="sub">dissolver, texto em cada foto</div></div>
    </div>
    <div class="peq">Usa as fotos escolhidas em Importar (${E.fotosSel.length}).</div>
  </section>
  <aside class="vidro col"><h3 class="t" data-ico="imagem">Fotos escolhidas</h3><div class="grade-thumbs">${E.fotosSel.map((f, i) => `<div class="thumb"><img src="${arq(f)}"><span class="num">${i + 1}</span></div>`).join('') || '<div class="vazio">Escolha fotos em Importar.</div>'}</div><button class="btn s p" id="ir-imp">Importar fotos</button></aside></div>`;
  $('#ir-imp').onclick = () => ir('importar');
  const RECEITAS = {
    kenburns: i => ({camera: i % 2 ? 'zoom_out' : 'zoom_in', transicao: 'dissolver', duracao: 3.5}),
    profundidade: i => ({camera: ['zoom_in', 'pan', 'travelling'][i % 3], transicao: 'dissolver', duracao: 4, paralaxe: true}),
    nervoso: i => ({camera: 'na_mao', transicao: i % 3 ? 'corte' : 'flash', duracao: 1.2, cor: {contraste: .25}}),
    lamina: i => ({camera: 'fixa', transicao: 'cortina', duracao: 2.6, trans_dur: .7}),
    orbita: i => ({camera: 'orbita', transicao: 'giro', duracao: 3}),
    slideshow: i => ({camera: i % 2 ? 'pan' : 'zoom_in', transicao: 'dissolver', duracao: 3, texto: 'Foto ' + (i + 1)}),
  };
  $$('[data-a]', c).forEach(k => k.onclick = () => {
    if (!E.fotosSel.length) return aviso('Escolha as fotos em Importar primeiro.', true);
    const f = RECEITAS[k.dataset.a];
    E.plano = {formato: {largura: 720, altura: 1280, fps: 24}, som: {sfx: k.dataset.a === 'nervoso' ? ['batida', 'whoosh'] : k.dataset.a === 'lamina' ? ['clique', 'whoosh', 'zumbido'] : ['whoosh']}, qualidade: 'previa',
      cenas: E.fotosSel.map((ft, i) => Object.assign({imagem: ft, trans_dur: .45, texto: '', intensidade: .5}, f(i), i ? {} : {transicao: 'corte'}))};
    E.modo = 'animar_' + k.dataset.a; E.planoInfo = null; E.referencia = ''; guardar(); ir('editar');
  });
};

TELAS.replicar = c => {
  c.innerHTML = `<div class="tela c3">
  <aside class="vidro col">
    <div class="linha"><button class="btn s p" id="aba-corpus">PixVerse (corpus)</button><button class="btn s p" id="aba-clonar">Clonar de um vídeo meu</button></div>
    <div id="lista-corpus" class="grade-thumbs" style="grid-template-columns:1fr 1fr"></div>
  </aside>
  <section class="vidro col" id="det"><div class="vazio">Escolha um vídeo do corpus à esquerda. Cada um tem o pedido original, as fotos e movimentos usados e o resultado.</div></section>
  <aside class="vidro col" id="det-lado"></aside></div>`;
  $('#aba-corpus').onclick = () => listarCorpus();
  $('#aba-clonar').onclick = () => clonar();
  listarCorpus();
  async function listarCorpus() {
    const r = await api('/api/corpus'); E.corpus = r.corpus;
    $('#lista-corpus').innerHTML = r.corpus.map(x => `<div class="thumb${E.corpusSel === x.id ? ' sel' : ''}" data-id="${esc(x.id)}">${x.primeiro ? `<img src="${arq(r.pasta + '\\' + x.id + '\\' + x.primeiro)}" loading="lazy">` : ''}<span class="rot">${esc(x.titulo)}<br>${esc(x.modo)} · ${esc(x.modelo)}${x.estudado ? '' : ' · não estudado'}</span></div>`).join('') || '<div class="vazio">Corpus vazio.</div>';
    $$('#lista-corpus .thumb').forEach(t => t.onclick = () => abrir(t.dataset.id));
    if (E.corpusSel) abrir(E.corpusSel);
  }
  async function abrir(id) {
    E.corpusSel = id; $$('#lista-corpus .thumb').forEach(t => t.classList.toggle('sel', t.dataset.id === id));
    const item = E.corpus.find(x => x.id === id);
    if (!item.estudado) {
      $('#det').innerHTML = `<h2>${esc(item.titulo)}</h2><div class="vazio">Ainda não estudado.</div><button class="btn" id="estudar">Estudar agora (medir e ler o pedido)</button>`;
      $('#estudar').onclick = tentar(async () => { const r = await api('/api/corpus/estudar', {id}); $('#det').insertAdjacentHTML('beforeend', `<div class="barra-prog"><i data-prog="${r.trabalho}"></i></div>`); await acompanhar(r.trabalho); listarCorpus(); });
      return;
    }
    const r = await api('/api/corpus/estudo?id=' + encodeURIComponent(id)); E.estudo = r;
    const comp = r.estudo.composicao || {}, al = r.estudo.alinhamento || {}, rec = r.estudo.receita || [];
    const dur = Math.max(0.1, ...r.cenas.map(x => x.fim_s));
    const cores = ['#be123c', '#7c2d12', '#5b21b6', '#0f766e', '#1d4ed8', '#a16207'];
    $('#det').innerHTML = `<h2 data-ico="olho">${esc(r.ficha.titulo || id)} <span class="tag">${esc(r.ficha.modo || '')}</span><span class="tag">${esc(r.ficha.modelo || '')}</span><span class="tag">${esc(r.ficha.qual || '')} · ${esc(r.ficha.prop || '')}</span></h2>
      <div class="lado"><div><div class="peq">Resultado do PixVerse (alvo, modelo de fora)</div><video src="${arq(r.video)}" controls preload="metadata"></video></div>
      <div><div class="peq">Fotos e movimentos que o autor deu (${r.fotos.length})</div><div class="grade-thumbs" style="grid-template-columns:repeat(3,1fr)">${r.fotos.map((f, i) => `<div class="thumb"><img src="${arq(f)}" loading="lazy"><span class="num">@image${i + 1}</span><span class="rot">${esc(PAPEIS[(comp.referencias || {})['@image' + (i + 1)]?.papel] || '')}</span></div>`).join('') || '<div class="vazio">só texto</div>'}</div></div></div>
      <h3 class="t">Linha do tempo medida (cenas) · traço azul = troca escondida · traço branco = marca do pedido</h3>
      <div class="tl-med">${r.cenas.map((s, i) => `<div class="seg" style="left:${s.inicio_s / dur * 100}%;width:${s.duracao_s / dur * 100}%;background:${cores[i % 6]}">${esc(CAMS[s.camera] || s.camera)}</div>`).join('')}${r.trocas.map(t => `<div class="mk" style="left:${t / dur * 100}%"></div>`).join('')}${(comp.trechos || []).map(t => `<div class="mp" style="left:${t.t0 / dur * 100}%"></div>`).join('')}</div>
      <div class="cx"><div class="t">O pedido lido pelo VID&amp;A (sem modelo)</div>${esc(comp.resumo || '')}</div>
      <div class="cx"><div class="t">Pedido x resultado</div>${al.nota_tempo == null ? 'O pedido não tem marcas de tempo para conferir.' : `Fidelidade ao tempo pedido: <b>${Math.round(al.nota_tempo * 100)}%</b> (erro médio ${al.erro_medio_s} s em ${al.marcas_pedidas} marcas)`}. Câmera pedida: ${esc((al.camera_pedida || []).map(x => CAMS[x] || x).join(', ') || '—')}; medida: ${esc((al.camera_medida || []).map(x => CAMS[x] || x).join(', '))}.</div>
      <h3 class="t">Pedido original (${esc(comp.idioma || '')})</h3><div class="pedido-orig mono">${esc(r.pedido)}</div>`;
    $('#det-lado').innerHTML = `<h3 class="t" data-ico="receita">Receita medida (${rec.length} peças)</h3>
      ${rec.slice(0, 24).map((p, i) => `<div class="passo"><span class="num">${i + 1}</span><span>${p.duracao}s · ${esc(CAMS[p.camera] || p.camera)}${i ? ' · ' + esc(TRANS[p.transicao] || p.transicao) : ''}${p.refs.length ? '<br><span class="peq">' + esc(p.refs.join(' ')) + '</span>' : ''}</span><span class="tag">${(p.paleta || []).map(x => `<i style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${esc(x)}"></i>`).join('')}</span></div>`).join('')}
      <button class="btn" id="rep-minhas" data-ico="imagem">Replicar com as minhas fotos (${E.fotosSel.length})</button>
      <button class="btn s" id="rep-ref" data-ico="olho">Replicar com as fotos dele (estudo)</button>
      <h3 class="t" data-ico="estrela">Misturar com outro vídeo (criatividade)</h3>
      <select id="mist">${E.corpus.filter(x => x.estudado && x.id !== id).map(x => `<option value="${esc(x.id)}">${esc(x.titulo)}</option>`).join('')}</select>
      <button class="btn s p" id="misturar">Misturar</button><div id="mist-res"></div>`;
    $('#rep-minhas').onclick = tentar(async () => { if (!E.fotosSel.length) return aviso('Escolha suas fotos em Importar.', true); await replicar(id, E.fotosSel); });
    $('#rep-ref').onclick = tentar(async () => replicar(id, []));
    $('#misturar').onclick = tentar(async () => {
      const m = (await api('/api/misturar', {a: id, b: $('#mist').value})).mistura;
      $('#mist-res').innerHTML = m.status !== 'ok' ? `<div class="vazio">${esc(m.status)}</div>` : `<div class="cx"><div class="t">Mistura (hipótese)</div>${Object.entries(m.mistura).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)} <span class="peq">(${esc(m.origem[k] === 'ambos' ? 'os dois' : m.origem[k])})</span>`).join('<br>')}<br><span class="alerta">Tensão: ${esc(m.tensao.join(', ') || 'nenhuma')}</span> · nota ${m.nota.toFixed(2)}</div>`;
    });
  }
  async function replicar(id, fotos) {
    const r = await api('/api/replicar', {id, fotos});
    E.plano = r.plano; E.planoInfo = null; E.referencia = id; E.modo = 'replica'; guardar();
    if (r.aviso) aviso(r.aviso);
    ir('editar');
  }
  async function clonar() {
    const r = await api('/api/importados');
    const vids = r.arquivos.filter(a => a.tipo === 'video');
    $('#lista-corpus').innerHTML = vids.map(v => `<div class="thumb" data-c="${esc(v.caminho)}"><video src="${arq(v.caminho)}#t=0.5" muted preload="metadata"></video><span class="rot">${esc(v.nome)}</span></div>`).join('') || '<div class="vazio">Importe um vídeo de referência em Importar.</div>';
    $('#det').innerHTML = '<div class="vazio">Escolha um vídeo seu à esquerda. O VID&amp;A mede cortes, câmera, cor e ritmo e monta a receita.</div>';
    $$('#lista-corpus .thumb').forEach(t => t.onclick = tentar(async () => {
      const j = await api('/api/medir', {caminho: t.dataset.c});
      $('#det').innerHTML = `<h2>Medindo ${esc(nomeArq(t.dataset.c))}…</h2><div class="barra-prog"><i data-prog="${j.trabalho}"></i></div>`;
      await acompanhar(j.trabalho, res => {
        const m = res.medidas;
        $('#det').innerHTML = `<h2>${esc(nomeArq(t.dataset.c))}</h2><video class="player" src="${arq(t.dataset.c)}" controls></video>
          <div class="kv"><span>Duração</span><span>${m.duracao_s} s · ${esc(m.proporcao)} · ${m.fps} qps</span><span>Cortes</span><span>${m.ritmo.cortes} (cena média ${m.ritmo.cena_media_s} s)</span><span>Trocas escondidas</span><span>${m.trocas_escondidas_s.join(' · ') || '—'}</span><span>Desenhos por segundo</span><span>${m.desenhos_por_segundo}</span><span>Som</span><span>${res.som && res.som.duracao_s ? `${res.som.n_batidas} batidas${res.som.bpm_mcr ? ' · ~' + res.som.bpm_mcr + ' bpm (MCR)' : ''}` : 'sem som'}</span></div>`;
        $('#det-lado').innerHTML = `<h3 class="t">Receita medida</h3>${res.receita.map((p, i) => `<div class="passo"><span class="num">${i + 1}</span><span>${p.duracao}s · ${esc(CAMS[p.camera] || p.camera)}${i ? ' · ' + esc(TRANS[p.transicao] || p.transicao) : ''}</span><span></span></div>`).join('')}<button class="btn" id="aplicar">Aplicar nas minhas fotos (${E.fotosSel.length})</button>`;
        $('#aplicar').onclick = () => {
          if (!E.fotosSel.length) return aviso('Escolha suas fotos em Importar.', true);
          E.plano = {formato: m.proporcao === '16:9' ? {largura: 1280, altura: 720, fps: 24} : m.proporcao === '1:1' ? {largura: 720, altura: 720, fps: 24} : {largura: 720, altura: 1280, fps: 24}, som: {sfx: ['whoosh']}, qualidade: 'previa',
            cenas: res.receita.map((p, i) => ({imagem: E.fotosSel[i % E.fotosSel.length], duracao: Math.max(0.4, p.duracao), camera: p.camera, transicao: i ? p.transicao : 'corte', trans_dur: p.transicao === 'cortina' ? .6 : .45, texto: ''}))};
          E.modo = 'clonar'; E.referencia = nomeArq(t.dataset.c); guardar(); ir('editar');
        };
      });
    }));
  }
};

TELAS.receita = c => {
  if (!E.plano) E.plano = planoVazio();
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col"><h3 class="t" data-ico="receita">Receita do vídeo atual (passos que o motor vai fazer, em ordem)</h3>
    ${E.plano.cenas.map((p, i) => `<div class="passo"><span class="num">${i + 1}</span><span><b>${esc(nomeArq(p.imagem) || 'fundo de cor')}</b> · ${p.duracao}s · ${esc(CAMS[p.camera] || p.camera)}${i ? ' · entra com ' + esc(TRANS[p.transicao] || p.transicao) : ''}${p.paralaxe ? ' · profundidade 2,5D' : ''}${p.texto ? ' · texto "' + esc(p.texto) + '"' : ''}${p.cor && Object.keys(p.cor).length ? ' · cor ' + esc(Object.entries(p.cor).map(([k, v]) => k + ' ' + (+v).toFixed(2)).join(', ')) : ''}</span><span class="tag">próprio</span></div>`).join('') || '<div class="vazio">Sem passos ainda.</div>'}
    <div class="passo"><span class="num">♪</span><span>Som sintetizado: ${esc((E.plano.som.sfx || []).map(s => SFX[s] || s).join(', ') || 'nenhum')}${E.plano.som.musica ? ' + música sua' : ''}</span><span class="tag">próprio</span></div>
    <div class="passo"><span class="num">⚙</span><span>Gravação H.264: placa de vídeo (NVENC) se livre; senão o processador (libx264)</span><span class="tag">ffmpeg</span></div>
    <div class="cx"><div class="t">Origem</div>${E.referencia ? 'Receita medida de <b>' + esc(E.referencia) + '</b>: reproduz o efeito medido, não copia código nem o vídeo.' : 'Receita montada pelo planejador e pela criatividade.'} Tudo fica no grafo do VID&amp;A (E:\\NERAEL_GEP\\vida.gep.sqlite), nunca no cérebro.</div>
  </section>
  <aside class="vidro col"><h3 class="t" data-ico="play">Testar</h3><button class="btn" id="r-prev">Prévia 480p</button><button class="btn s" id="r-var">Variações da criatividade</button><button class="btn s p" id="r-ed">Editar os passos</button><button class="btn s p" id="r-gr">Ver no grafo</button></aside></div>`;
  $('#r-prev').onclick = tentar(() => criar(E.plano, 'previa', E.modo || 'receita'));
  $('#r-var').onclick = () => { ir('editar'); setTimeout(() => $('#variar')?.click(), 60); };
  $('#r-ed').onclick = () => ir('editar'); $('#r-gr').onclick = () => ir('grafo');
};

TELAS.avaliar = c => {
  c.innerHTML = `<div class="tela c1"><section class="vidro col">
    <h3 class="t" data-ico="alvo">Avaliar às cegas · o programa não mostra como cada vídeo foi feito antes da sua nota</h3>
    <div class="balao">Dê uma nota de 0 a 10 e marque os defeitos. A nota vira peso no grafo: a câmera e a transição usadas ganham (nota acima de 5) ou perdem (abaixo de 5). Nada é apagado.</div>
    <div id="lote" class="grade-thumbs" style="grid-template-columns:repeat(auto-fill,minmax(300px,1fr))"></div>
    <h3 class="t" data-ico="salvar">Notas desta sessão (cada nota já fica gravada no disco ao clicar em Gravar)</h3>
    <div class="linha"><button class="btn p" id="av-salvar">💾 Salvar arquivo (Downloads)</button><button class="btn s p" id="av-copiar">📋 Copiar</button><span class="peq" id="av-onde"></span></div>
    <textarea id="av-texto" readonly style="min-height:110px;font-family:Consolas,monospace;font-size:11.5px"></textarea>
  </section></div>`;
  const sessao = () => { try { return JSON.parse(localStorage.getItem('vida_notas_sessao') || '[]'); } catch (e) { return []; } };
  const mostrar = () => { $('#av-texto').value = JSON.stringify(sessao(), null, 1); };
  mostrar();
  $('#av-salvar').onclick = tentar(async () => { const r = await api('/api/avaliacoes/salvar', {itens: sessao()}); $('#av-onde').textContent = '✓ salvo em ' + r.arquivo; aviso('Arquivo salvo: ' + r.arquivo); });
  $('#av-copiar').onclick = async () => {
    const t = $('#av-texto').value;
    try { await navigator.clipboard.writeText(t); aviso('Copiado.'); }
    catch (e) { const a = $('#av-texto'); a.removeAttribute('readonly'); a.select(); const ok = document.execCommand('copy'); a.setAttribute('readonly', ''); aviso(ok ? 'Copiado (plano B).' : 'Não consegui copiar: selecione o texto da caixa e use Ctrl+C.', !ok); }
  };
  (async () => {
    const l = (await api('/api/avaliar/lote?n=5')).lote;
    $('#lote').innerHTML = l.length ? l.map(x => `<div class="cartao" data-n="${x.numero}" style="cursor:default"><h4>Vídeo ${x.codigo}</h4><video class="player" src="${arq(x.arquivo)}" controls preload="metadata" style="max-height:38vh"></video>
      <div class="ctrl-p">Nota <b data-nv>5</b><input type="range" min="0" max="10" step="1" value="5" class="nota-sl"></div>
      <div class="chips">${DEFEITOS.map(d => `<span class="chip" data-d="${esc(d)}">${esc(d)}</span>`).join('')}</div>
      <input placeholder="comentário (opcional)" maxlength="600"><button class="btn p" data-grava>Gravar nota</button><div data-rev class="peq"></div></div>`).join('') : '<div class="vazio">Nenhum vídeo sem nota. Faça prévias em Editar.</div>';
    $$('#lote .cartao').forEach(k => {
      k.querySelector('input[type=range]').oninput = e => k.querySelector('[data-nv]').textContent = e.target.value;
      k.querySelectorAll('.chip').forEach(ch => ch.onclick = () => ch.classList.toggle('on'));
      k.querySelector('[data-grava]').onclick = tentar(async () => {
        const r = await api('/api/avaliar', {numero: +k.dataset.n, nota: +k.querySelector('input[type=range]').value, defeitos: [...k.querySelectorAll('.chip.on')].map(x => x.dataset.d), texto: k.querySelector('input:not([type])').value});
        const p = r.revelado.plano || {};
        try { const l = JSON.parse(localStorage.getItem('vida_notas_sessao') || '[]'); l.push({numero: r.revelado.numero, codigo: k.querySelector('h4').textContent.slice(-1), nota: +k.querySelector('input[type=range]').value, defeitos: [...k.querySelectorAll('.chip.on')].map(x => x.dataset.d), comentario: k.querySelector('input:not([type])').value, modo: r.revelado.modo, quando: new Date().toISOString()}); localStorage.setItem('vida_notas_sessao', JSON.stringify(l)); $('#av-texto').value = JSON.stringify(l, null, 1); } catch (e) {}
        k.querySelector('[data-rev]').innerHTML = `✓ gravado. Era o nº ${r.revelado.numero} (${esc(r.revelado.modo || '')}): ${esc((p.cenas || []).map(x => CAMS[x.camera] || x.camera).join(' → '))}`;
        k.querySelector('[data-grava]').disabled = true;
      });
    });
  })().catch(e => aviso(e.message, true));
};

TELAS.exportar = c => {
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col"><h3 class="t" data-ico="video">Vídeos criados (numerados)</h3><div id="saidas" class="grade-thumbs" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr))"></div></section>
  <aside class="vidro col"><h3 class="t" data-ico="lista">Fila (um trabalho pesado por vez)</h3><div id="fila"></div>
    <button class="btn s p" id="ab-saidas" data-ico="pasta">Abrir a pasta de saídas</button>
    <div class="cx"><div class="t">Publicar</div>Antes de publicar vídeo com rosto de pessoa real, marque "conteúdo alterado" na plataforma (regra do YouTube para conteúdo alterado ou sintético). Cada saída tem um .json com a receita, a origem das fotos e o que o programa fez.</div></aside></div>`;
  $('#ab-saidas').onclick = tentar(() => api('/api/abrir_pasta', {qual: 'saidas'}));
  const carregar = async () => {
    const [f, s] = await Promise.all([api('/api/fila'), api('/api/saidas')]);
    $('#fila').innerHTML = f.fila.length ? f.fila.map(t => `<div class="item-fila"><span><b>${esc(t.titulo)}</b><br><span class="peq" data-est="${t.id}">${esc(estadoTxt(t))}</span>${t.erro ? '<br><span class="erro peq">' + esc(t.erro) + '</span>' : ''}${t.aviso ? '<br><span class="alerta peq">' + esc(t.aviso) + '</span>' : ''}</span>${['na_fila', 'rodando'].includes(t.estado) ? `<button class="btn s p" data-cancel="${t.id}">parar</button>` : '<span></span>'}<div class="barra-prog" style="grid-column:1/3"><i data-prog="${t.id}" style="width:${Math.round(t.progresso * 100)}%"></i></div></div>`).join('') : '<div class="vazio">fila vazia</div>';
    $$('[data-cancel]').forEach(b => b.onclick = tentar(async () => { await api('/api/cancelar', {id: b.dataset.cancel}); carregar(); }));
    f.fila.filter(t => ['na_fila', 'rodando'].includes(t.estado)).forEach(t => { if (!E.trabalhos[t.id]) acompanhar(t.id); });
    $('#saidas').innerHTML = s.saidas.length ? s.saidas.map(x => `<div class="thumb" data-n="${x.numero}" style="aspect-ratio:9/12"><video src="${arq(x.arquivo)}#t=0.6" muted preload="metadata"></video><span class="num">${x.numero}</span><span class="rot">${esc(x.modo || '')} · ${x.relatorio?.largura}×${x.relatorio?.altura} · ${x.nota == null ? 'sem nota' : 'nota ' + x.nota}</span></div>`).join('') : '<div class="vazio">nenhum vídeo ainda</div>';
    $$('#saidas .thumb').forEach(t => t.onclick = () => { E.ultimoResultado = s.saidas.find(x => x.numero == t.dataset.n); ir('resultado'); });
  };
  carregar().catch(e => aviso(e.message, true));
};

TELAS.resultado = c => {
  const r = E.ultimoResultado;
  if (!r) { c.innerHTML = '<div class="vazio">Nenhum resultado aberto. Escolha um vídeo em Exportar e fila.</div>'; return; }
  const rel = r.relatorio || {};
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col"><h2 data-ico="video">Saída nº ${r.numero} · ${esc(r.modo || '')}</h2><video class="player" src="${arq(r.arquivo)}" controls autoplay></video>
    ${r.referencia ? `<div class="peq">Réplica de ${esc(r.referencia)}</div>` : ''}</section>
  <aside class="vidro col"><h3 class="t">O que foi feito</h3>
    <div class="kv"><span>Tamanho</span><span>${rel.largura}×${rel.altura} · ${rel.fps} qps · ${rel.duracao_s} s</span><span>Qualidade</span><span>${rel.qualidade === 'final' ? 'final' : 'prévia 480p'}</span><span>Gravação</span><span>${rel.placa_de_video ? 'placa de vídeo (NVENC)' : 'processador (libx264)'} · ${rel.segundos} s</span><span>Som</span><span>${rel.som ? 'sim' : 'não'}</span><span>Nota</span><span>${r.nota == null ? 'sem nota' : r.nota}</span><span>Grafo</span><span>${esc(r.episodio_gep || '—')}</span><span>Arquivo</span><span class="mono">${esc(r.arquivo)}</span></div>
    ${rel.aviso ? `<div class="alerta peq">${esc(rel.aviso)}</div>` : ''}${rel.aviso_vaga ? `<div class="alerta peq">${esc(rel.aviso_vaga)}</div>` : ''}
    ${r.fonte ? `<div class="peq">${r.fonte === 'fonte_grafo_vida' ? 'Feito pelo próprio grafo.' : 'Feito pelo modelo aberto Wan2.2 (reserva); o grafo guardou pedido, regulagens e o movimento medido.'} Efeito: <b>${esc(r.efeito || '')}</b>${r.prompt_en ? '<br>Frase usada: ' + esc(r.prompt_en) : ''}${r.sombra && r.sombra.semelhanca != null ? '<br>Tentativa do grafo sozinho: semelhança ' + r.sombra.semelhanca : ''}</div>` : ''}
    ${r.plano ? `<button class="btn" id="refazer-aj" data-ico="receita">Refazer com ajuste</button>
    <button class="btn s" id="final2" data-ico="salvar">Fazer o final em resolução cheia</button>` : ''}
    <button class="btn s p" data-ir="avaliar">Avaliar às cegas</button><button class="btn s p" data-ir="grafo">Ver no grafo</button>
    <button class="btn s p" id="ab-pasta">Abrir pasta</button><button class="btn s p" data-ir="inicio">Novo vídeo</button></aside></div>`;
  c.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
  if (r.plano) {
    $('#refazer-aj').onclick = () => { E.plano = JSON.parse(JSON.stringify(r.plano)); E.referencia = r.referencia || ''; guardar(); ir('editar'); };
    $('#final2').onclick = tentar(() => criar(r.plano, 'final', r.modo || 'final', r.entrada, r.referencia));
  }
  $('#ab-pasta').onclick = tentar(() => api('/api/abrir_pasta', {qual: 'saidas'}));
};

TELAS.grafo = c => {
  c.innerHTML = `<div class="tela c2">
  <section class="vidro col"><h3 class="t" data-ico="grafo">Grafo do VID&amp;A (formato do cérebro, contrato GEP V1) · arquivo separado, nunca o .ngb</h3>
    <svg id="sv" class="sv-grafo"></svg><div id="pesos"></div></section>
  <aside class="vidro col"><h3 class="t">Números</h3><div id="g-num" class="kv"></div><h3 class="t">Últimos vídeos (episódios)</h3><div id="g-ep"></div>
    <h3 class="t" data-ico="estrela">Criatividade (separada do cérebro)</h3><div id="g-cri" class="cx"></div></aside></div>`;
  (async () => {
    const g = await api('/api/grafo');
    if (!g.ok) { $('#pesos').innerHTML = '<div class="vazio">' + esc(g.resumo.erro) + '</div>'; return; }
    const r = g.resumo;
    $('#g-num').innerHTML = `<span>Arquivo</span><span class="mono">${esc(r.arquivo)}</span><span>Nós</span><span>${r.nos}</span><span>Ligações</span><span>${r.arestas}</span><span>Vídeos feitos</span><span>${r.episodios}</span><span>Com nota</span><span>${r.avaliados}</span>` + Object.entries(r.camadas).map(([k, v]) => `<span>camada ${esc(k)}</span><span>${v}</span>`).join('');
    $('#g-ep').innerHTML = r.ultimos_episodios.map(e => `<div class="item-fila"><span class="peq">${esc(e.quando.slice(0, 16).replace('T', ' '))} · ${esc(e.entrada.slice(0, 60))}</span><span class="tag">${e.nota == null ? '—' : (e.nota * 10).toFixed(0)}</span></div>`).join('') || '<div class="vazio">nenhum ainda</div>';
    const cr = g.criatividade; $('#g-cri').innerHTML = `${cr.ligada ? 'ligada' : 'desligada'} · ${cr.receitas_aprendidas} receitas · ${cr.pecas_conhecidas} peças · ${cr.vizinhancas} vizinhanças<br><span class="peq">${esc((cr.origem || {}).arquivo || '')}</span>`;
    const pesos = Object.entries(g.pesos).sort((a, b) => b[1].usos - a[1].usos);
    $('#pesos').innerHTML = '<table class="c"><tr><th>Peça</th><th>usos</th><th>sucessos</th><th>falhas</th><th>nota</th></tr>' + pesos.map(([k, v]) => `<tr><td>${esc(v.texto)}</td><td>${v.usos}</td><td>${v.sucessos}</td><td>${v.falhas}</td><td>${v.nota}</td></tr>`).join('') + '</table>';
    // desenho: câmeras num círculo, ligações "antes_de" com espessura pelo uso
    const sv = $('#sv'), W = sv.clientWidth || 800, H = 360;
    const nos = [...new Set(g.sequencias.flatMap(s => [s[0], s[1]]))];
    const pos = {}; nos.forEach((n, i) => { const a = i / nos.length * Math.PI * 2; pos[n] = [W / 2 + Math.cos(a) * (W / 2 - 90), H / 2 + Math.sin(a) * (H / 2 - 40)]; });
    sv.setAttribute('viewBox', `0 0 ${W} ${H}`);
    sv.innerHTML = '<defs><marker id="sx" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#fb923c"/></marker></defs>' +
      g.sequencias.map(([a, b, u]) => `<line x1="${pos[a][0]}" y1="${pos[a][1]}" x2="${pos[b][0]}" y2="${pos[b][1]}" stroke="#fb923c" stroke-opacity=".55" stroke-width="${Math.min(6, 0.6 + u * 0.5)}" marker-end="url(#sx)"/>`).join('') +
      nos.map(n => `<g><circle cx="${pos[n][0]}" cy="${pos[n][1]}" r="18" fill="#be123c" stroke="#fff" stroke-width="1"/><text x="${pos[n][0]}" y="${pos[n][1] + 32}" fill="#fff" font-size="11" text-anchor="middle">${esc(CAMS[n.replace('camera_', '')] || n)}</text></g>`).join('');
  })().catch(e => aviso(e.message, true));
};

TELAS.config = c => {
  c.innerHTML = `<div class="tela c2"><section class="vidro col"><h3 class="t" data-ico="engrenagem">Configurações (valem no próximo trabalho)</h3><div id="cfg"></div><div class="linha"><button class="btn" id="salvar">Salvar</button><button class="btn s" id="padrao">Restaurar padrão</button></div></section>
  <aside class="vidro col"><h3 class="t">Peças em uso</h3><div id="pecas" class="kv"></div><h3 class="t">Pastas</h3><div id="pastas" class="kv"></div></aside></div>`;
  let cfg, padrao;
  const ROT = {placa_de_video: 'Usar a placa de vídeo para gravar (cai sozinho para o processador)', qualidade_padrao: 'Qualidade padrão', teto_ram_gb: 'Teto de RAM do estudo (GB)', limite_corte: 'Limite de corte na medição (0 a 255)', variacoes: 'Quantas variações a criatividade propõe', fps: 'Quadros por segundo padrão', auto_fechar: 'Fechar o servidor quando a janela fechar'};
  const desenhar = () => { $('#cfg').innerHTML = Object.entries(cfg).map(([k, v]) => `<div class="linha"><span style="flex:1">${esc(ROT[k] || k)}</span>${typeof v === 'boolean' ? `<input type="checkbox" data-k="${k}"${v ? ' checked' : ''}>` : k === 'qualidade_padrao' ? seletor({previa: 'prévia 480p', final: 'final'}, v, `data-k="${k}"`) : `<input type="number" data-k="${k}" value="${v}" style="width:90px">`}</div>`).join(''); };
  api('/api/config').then(r => { cfg = r.config; padrao = r.padrao; desenhar(); });
  $('#salvar').onclick = tentar(async () => { $$('#cfg [data-k]').forEach(i => cfg[i.dataset.k] = i.type === 'checkbox' ? i.checked : i.tagName === 'SELECT' ? i.value : +i.value); cfg = (await api('/api/config', {config: cfg})).config; desenhar(); aviso('Configurações salvas.'); });
  $('#padrao').onclick = () => { cfg = {...padrao}; desenhar(); };
  api('/api/estado').then(s => {
    $('#pecas').innerHTML = Object.entries(s.pecas.origem).map(([k, v]) => `<span>${esc(k)}</span><span class="mono">${esc(v.arquivo || v.erro || '')}${v.reserva ? ' (cópia de reserva)' : ''}</span>`).join('');
    $('#pastas').innerHTML = Object.entries(s.pastas).map(([k, v]) => `<span>${esc(k)}</span><span class="mono">${esc(v)}</span>`).join('') + `<span>corpus</span><span class="mono">${esc(s.corpus)}</span><span>grafo</span><span class="mono">${esc(s.grafo.arquivo)}</span>`;
  });
};

TELAS.ajuda = c => {
  const B = [
    ['Início', 'Escreva o que quer e clique em Fazer. O VID&A monta um plano (cenas, câmera, transições, som) e mostra o que assumiu antes de rodar.'],
    ['Os 3 modos', '<b>Réplica</b>: escolha um vídeo do PixVerse em Replicar e refaça a receita com as suas fotos. <b>Clonar</b>: importe um vídeo seu de referência e o VID&A mede e aplica. <b>Do zero</b>: pedido curto + fotos.'],
    ['Importar', 'Arraste fotos, vídeos e sons. Clique nas fotos na ordem em que devem aparecer.'],
    ['Editar', 'Cada cena tem duração, câmera, transição de entrada, texto e profundidade 2,5D. "Prévia 480p" é rápida; "Vídeo final" usa a resolução cheia e pede a vaga de processo pesado.'],
    ['Efeitos e cor', 'Temperatura, contraste, saturação, brilho, vinheta e grão, numa cena ou em todas. Prontos: quente, frio, vintage, cinema, terror, sonho, preto e branco, vibrante.'],
    ['Replicar (PixVerse)', 'Mostra o pedido original, as fotos e movimentos que o autor deu, a linha do tempo medida (cenas, trocas escondidas) e a fidelidade do resultado ao pedido. A receita medida vira plano com as suas fotos.'],
    ['Avaliar às cegas', 'Nota de 0 a 10 e defeitos marcados. A nota reforça ou enfraquece no grafo a câmera e a transição usadas. Nada é apagado.'],
    ['Grafo', 'Tudo o que o VID&A aprende fica em E:\\NERAEL_GEP\\vida.gep.sqlite, no formato do cérebro, para encaixar no Nerael depois. O programa nunca escreve no cérebro.'],
    ['Limite honesto', 'Sem modelo gerador de fora, o VID&A não inventa movimento de pessoa nem troca roupa como o PixVerse. Ele anima as suas fotos (câmera, profundidade, transições, cor, texto, som) e aprende a ordem e o ritmo dos vídeos do corpus.'],
  ];
  c.innerHTML = `<div class="tela c1"><section class="vidro col"><h3 class="t" data-ico="livro">Ajuda · modo instrução (F1 abre aqui)</h3>${B.map(([t, x]) => `<div class="balao"><b>${esc(t)}.</b> ${x}</div>`).join('')}</section></div>`;
};

// ------------------------------------------------------------------ início (depois do icones.js pôr os ícones da fita)
function inicial() {   // #tela=replicar&corpus=ID abre direto (usado pela galeria de telas)
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get('corpus')) E.corpusSel = h.get('corpus');
  ir(TELAS[h.get('tela')] ? h.get('tela') : 'inicio'); atualizarStatus();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', inicial); else inicial();
