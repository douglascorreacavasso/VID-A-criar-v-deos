"use strict";
const Grafo=require("./cain_r24/R17/motores/grafo_aprendizado.js");
let s="";process.stdin.setEncoding("utf8");process.stdin.on("data",c=>{s+=c;if(s.length>2e6)process.exit(2)});
process.stdin.on("end",()=>{try{const x=JSON.parse(s),g=new Grafo("vida-cain-edit",{tarefa:"validated-variants",armazenamento:null});for(const f of x.rows)f.roles.forEach((v,i)=>g.registrar("scene-"+i,v,"scene-"+(i+1),f.positive,1,null,f.receipt+"-"+i));const scores={};for(const a of g.arestas())scores[a.acao]=(scores[a.acao]||0)+a.acertos-a.erros;console.log(JSON.stringify({scores,stats:g.estatisticas()}))}catch(e){process.exitCode=1}});
