# -*- coding: utf-8 -*-
"""MESA INTERNA, parte 4 (Claude, 02/11/2026, pedido do Douglas): ideias de projetos públicos do GitHub reescritas do zero, fundidas e sem LLM.
Nenhum código de terceiros foi copiado: só o algoritmo publicado. Infraestrutura de Claude; o que sair daqui é hipótese, nunca fato.
Só o que o inventário não achou no cérebro (o que já existia ficou fora; ver FUSAO_E_EXCLUSOES.md).

P16 Novidade e espécies   (pyribs, pymap_elites, Novelty-Search-Live, neat-python, fast-cma-es): dá nota real ao que P7 guarda.
P17 Espaço global         (axon, emily-li/gws, biomind, Ada, cortex_agent): pensamentos competem; só coalizão de programas diferentes acende.
P18 Sono consolidador     (agent-dream-cycle, cogmem, REM, SleepReplayConsolidation, HebbianMetaLearning, muninndb): falha contra o sucesso mais parecido.
P19 Impasse e subobjetivo (Soar, h-DQN, FeatureControlHRL): travou vira subobjetivo; resolvido com prova vira regra proposta.
P20 Verificador por informação (pymdp, byokg, muninndb): escolhe o teste que mais informa e atualiza a crença por Bayes; fecha a verificação de hipóteses.
P21 Imaginação gêmea      (DreamerV3 from scratch, TwinNetworks, csm, ibp-pytorch): simula o factual e o contrafactual com o MESMO acaso.
P22 Construtor por restrições (WaveFunctionCollapse, ndwfc, oisin, DeBroglie): monta o novo obedecendo às vizinhanças vistas, em N dimensões.
P23 Mistura conceitual    (conceptual_blending_project, The-NOC-List, Balanced Blended Space): junta dois quadros; a tensão entre eles é a parte criativa.
P24 Substrato espontâneo  (reservoirpy, ng-rc, Lenia, particle-life, brian2): pulsos que nascem sozinhos (ideia do Douglas). Fica atrás de chave, desligado.
P25 Gerador de mundos     (mazelab, gym-multigrid, minrl, conan-procedural-quest): cria mundos com regras
                          próprias, sempre com saída provada, e põe os programas à prova neles. O que acontece lá é simulação.
"""
import math
import random


def _num(x, padrao=0.0):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else padrao


def _lim(x, a=0.0, b=1.0, padrao=0.0):
    return max(a, min(b, _num(x, padrao)))


def _termos(x):
    if isinstance(x, str):
        return frozenset([x]) if x.strip() else frozenset()
    try:
        return frozenset(str(t) for t in x if t is not None and str(t).strip())
    except TypeError:
        return frozenset()


def _jaccard(a, b):
    return len(a & b) / len(a | b) if a or b else 0.0


# ------------------------------------------------------------------ P16
class NovidadeEspecies:
    """Novidade = distância média aos k vizinhos mais próximos no histórico. Espécie (NEAT) divide a nota entre os parecidos, para um tipo só não
    dominar. Limiar de entrada se ajusta sozinho (Lehman). escolher_pai favorece quem melhorou há pouco, sem zerar ninguém (emissor do CMA-ME)."""
    def __init__(self, k=5, maximo=500, delta=0.6, peso_qualidade=0.4, max_especies=200):
        self.k, self.maximo = max(1, int(k)), max(2, int(maximo))
        self.delta, self.w, self.max_esp = _lim(delta, 0.05, 1.0, 0.6), _lim(peso_qualidade), max(1, int(max_especies))
        self.hist, self.vistos, self.especies = [], set(), []      # espécie: {"rep", "n", "ganho", "melhor"}
        self.limiar, self._aceitos, self._vistas = 0.3, 0, 0
        self.ja, self.max_ja = set(), max(self.maximo, 20000)      # tudo o que já passou, tenha entrado ou não no histórico

    def novidade(self, termos):
        t = _termos(termos)
        if not t:
            return 0.0
        if not self.hist:
            return 1.0
        d = sorted(1.0 - _jaccard(t, h) for h in self.hist)[: self.k]
        return sum(d) / len(d)

    def _especie(self, t):
        melhor, dist = None, 2.0
        for e in self.especies:
            d = 1.0 - _jaccard(t, e["rep"])
            if d < dist:
                melhor, dist = e, d
        if melhor is not None and (dist < self.delta or len(self.especies) >= self.max_esp):
            return melhor
        e = {"rep": t, "n": 0, "ganho": 0.0, "melhor": None}
        self.especies.append(e)
        return e

    def avaliar(self, termos, qualidade=0.0):
        """Devolve {"nota", "novidade", "compartilhada", "especie", "entrou"} ou None se não há o que avaliar. Repetição exata vale zero."""
        t = _termos(termos)
        if not t:
            return None
        q = _lim(qualidade)
        if t in self.ja:      # bug do estresse: item fraco, que não entrou no histórico, valia novidade de novo a cada repetição
            return {"nota": 0.0, "novidade": 0.0, "compartilhada": 0.0, "especie": None, "entrou": False, "repetido": True}
        if len(self.ja) >= self.max_ja:
            self.ja.clear()
        self.ja.add(t)
        nov = self.novidade(t)
        e = self._especie(t)
        e["n"] += 1
        nota = (1.0 - self.w) * nov + self.w * q
        if e["melhor"] is None or nota > e["melhor"]:
            e["ganho"] = max(0.0, nota - (e["melhor"] or 0.0))
            e["melhor"] = nota
        else:
            e["ganho"] *= 0.9
        entrou = nov >= self.limiar
        self._vistas += 1
        if entrou:
            self._aceitos += 1
            self.hist.append(t)
            self.vistos.add(t)
            if len(self.hist) > self.maximo:
                self.vistos.discard(self.hist.pop(0))
        if self._vistas >= 50:      # muitos aceitos: exige mais; poucos: exige menos
            taxa = self._aceitos / self._vistas
            self.limiar = max(0.05, min(0.95, self.limiar * (1.1 if taxa > 0.3 else 0.9 if taxa < 0.05 else 1.0)))
            self._aceitos = self._vistas = 0
        return {"nota": nota, "novidade": nov, "compartilhada": nota / math.sqrt(e["n"]), "especie": self.especies.index(e), "entrou": entrou, "repetido": False}

    def escolher_pai(self, rnd):
        if not self.especies:
            return None
        pesos = [0.05 + e["ganho"] for e in self.especies]
        return rnd.choices(range(len(self.especies)), weights=pesos)[0]


# ------------------------------------------------------------------ P17
class EspacoGlobal:
    """Teoria do espaço global: capacidade pequena, a energia decai, e só uma coalizão de programas DIFERENTES acende e é transmitida.
    Depois de acender, o assunto entra em refratário: a atenção anda. Silêncio é um resultado válido."""
    def __init__(self, capacidade=32, limiar=1.0, decaimento=0.8, refratario=20, afinidade=0.2):
        self.cap, self.limiar, self.dec = max(2, int(capacidade)), max(0.01, _num(limiar, 1.0)), _lim(decaimento, 0.0, 0.99, 0.8)
        self.refr, self.afin = max(0, int(refratario)), _lim(afinidade, 0.01, 1.0, 0.2)
        self.itens, self.t, self.acesos, self.transmissoes = [], 0, {}, 0

    def propor(self, programa, termos, ativacao, conteudo=None):
        t = _termos(termos)
        a = _lim(ativacao, padrao=-1.0)
        if not programa or not t or a <= 0.0:
            return False
        for x in self.itens:
            if x["p"] == programa and x["t"] == t:
                x["e"] = max(x["e"], a)      # o mesmo programa insistindo não soma: spam não acende
                return True
        self.itens.append({"p": programa, "t": t, "e": a, "c": conteudo})
        if len(self.itens) > self.cap:
            self.itens.remove(min(self.itens, key=lambda x: x["e"]))
        return True

    def ciclo(self):
        """Devolve o que acendeu neste ciclo, no máximo um, ou None."""
        self.t += 1
        melhor, nota, coal = None, 0.0, None
        for a in self.itens:
            if self.t - self.acesos.get(a["t"], -10 ** 9) <= self.refr:
                continue
            c = [b for b in self.itens if b is not a and b["p"] != a["p"] and _jaccard(a["t"], b["t"]) >= self.afin]
            if not c:
                continue
            n = a["e"] + 0.5 * sum(b["e"] for b in c)
            if n > nota:
                melhor, nota, coal = a, n, c
        saida = None
        if melhor is not None and nota >= self.limiar:
            self.acesos[melhor["t"]] = self.t
            self.transmissoes += 1
            saida = {"programa": melhor["p"], "termos": melhor["t"], "forca": nota, "conteudo": melhor["c"], "fontes": sorted({melhor["p"]} | {b["p"] for b in coal}), "tipo": "hipotese"}
            for b in [melhor] + coal:
                b["e"] *= 0.2      # quem acendeu gasta a energia
        for x in self.itens:
            x["e"] *= self.dec
        self.itens = [x for x in self.itens if x["e"] >= 0.02]
        if len(self.acesos) > 2000:
            self.acesos = {k: v for k, v in self.acesos.items() if self.t - v <= self.refr}
        return saida


# ------------------------------------------------------------------ P18
class SonoConsolidador:
    """Sono em fases: repete a FALHA contra o sucesso mais parecido, abstrai o que se repete em experiências distintas, reforça por coativação (Hebb) com
    redução geral a cada ciclo (homeostase sináptica) e esquece da RAM o que perdeu retenção. Não apaga nada do cérebro; tudo que sai é hipótese."""
    def __init__(self, maximo=2000, min_apoio=3, lr=0.2, reducao=0.9, corte=0.01, max_arestas=20000, meia_vida=50.0):
        self.exp, self.maximo, self.min_apoio = {}, max(2, int(maximo)), max(2, int(min_apoio))
        self.lr, self.red, self.corte, self.max_arestas = _lim(lr, 0.01, 1.0, 0.2), _lim(reducao, 0.0, 0.999, 0.9), _lim(corte), max(1, int(max_arestas))
        self.w, self.ciclos, self.k = {}, 0, math.log(2) / max(1.0, _num(meia_vida, 50.0))

    def viver(self, id_, termos, ok, surpresa=0.0):
        t = _termos(termos)
        if id_ is None or not t or ok not in (True, False, None):
            return False
        id_ = str(id_)
        self.exp[id_] = {"t": t, "ok": ok, "s": _lim(abs(_num(surpresa))), "ret": 1.0, "replays": 0}
        if len(self.exp) > self.maximo:
            del self.exp[min(self.exp, key=lambda i: (self.exp[i]["ret"], self.exp[i]["ok"] is False))]
        return True

    def ciclo(self, rnd, n_replays=8):
        self.ciclos += 1
        falhas = [i for i, e in self.exp.items() if e["ok"] is False]
        sucessos = [i for i, e in self.exp.items() if e["ok"] is True]
        licoes = []
        if falhas and sucessos:
            pesos = [0.1 + self.exp[i]["s"] for i in falhas]
            n = max(0, min(int(_num(n_replays, 8)), 64))      # bug do estresse: n_replays 1e12 travava o sono
            for f in dict.fromkeys(rnd.choices(falhas, weights=pesos, k=n)) if n else ():
                ef = self.exp[f]
                s = max(sucessos, key=lambda i: (_jaccard(ef["t"], self.exp[i]["t"]), i))
                es = self.exp[s]
                comum = ef["t"] & es["t"]
                ef["replays"] += 1
                ef["ret"] = min(1.0, ef["ret"] + 0.2)
                self._hebb(ef["t"])
                if comum and es["t"] - ef["t"]:
                    licoes.append({"falha": f, "sucesso": s, "comum": sorted(comum), "tentar": sorted(es["t"] - ef["t"])[:8], "tipo": "hipotese"})
        for k in list(self.w):      # homeostase: tudo encolhe um pouco, o que não foi repetido some
            self.w[k] *= self.red
            if self.w[k] < self.corte:
                del self.w[k]
        return {"licoes": licoes, "esquemas": self._abstrair(), "esquecidas": self._esquecer()}

    def _hebb(self, termos):
        ts = sorted(termos)[:12]
        for i, a in enumerate(ts):
            for b in ts[i + 1:]:
                self.w[(a, b)] = min(1.0, self.w.get((a, b), 0.0) + self.lr * (1.0 - self.w.get((a, b), 0.0)))
        if len(self.w) > self.max_arestas:
            for k in sorted(self.w, key=self.w.get)[: len(self.w) - self.max_arestas]:
                del self.w[k]

    def _abstrair(self, teto=20):
        c = {}
        for e in self.exp.values():
            ts = sorted(e["t"])[:12]
            for i, a in enumerate(ts):
                for b in ts[i + 1:]:
                    c[(a, b)] = c.get((a, b), 0) + 1      # cada experiência conta uma vez por par
        bons = sorted(((n, p) for p, n in c.items() if n >= self.min_apoio), reverse=True)[:teto]
        return [{"termos": list(p), "apoio": n, "tipo": "hipotese"} for n, p in bons]

    def _esquecer(self):
        f = math.exp(-self.k)
        fora = []
        for i, e in self.exp.items():
            e["ret"] *= f
            if e["ret"] < 0.05 and e["ok"] is not False:      # falha sem resolver fica mais tempo: é o que ensina
                fora.append(i)
            elif e["ret"] < 0.005:
                fora.append(i)
        for i in fora:
            del self.exp[i]
        return len(fora)


# ------------------------------------------------------------------ P19
class ImpasseSubobjetivo:
    """Soar: sem candidato, empate ou conflito não é fim de linha, é um subobjetivo novo na pilha. Resolver com prova gera uma regra proposta (chunk).
    Sem prova, nada é aprendido. Pilha tem teto, o mesmo objetivo não entra duas vezes e o que falha demais é largado."""
    def __init__(self, profundidade=5, margem=0.05, max_tentativas=3, max_regras=5000):
        self.prof, self.margem, self.max_tent, self.max_regras = max(1, int(profundidade)), _lim(margem), max(1, int(max_tentativas)), max(1, int(max_regras))
        self.pilha, self.regras, self.tent, self.largados = [], [], {}, set()

    def avaliar(self, objetivo, candidatos):
        """candidatos: lista de (nome, nota) ou (nome, nota, contra). "contra" nomeia outro candidato que este contradiz. Devolve decidido ou impasse."""
        if objetivo is None or not str(objetivo).strip():
            return {"estado": "invalido"}
        objetivo = str(objetivo)
        if objetivo in self.largados:
            return {"estado": "largado", "objetivo": objetivo}
        cs = [c for c in (candidatos or []) if isinstance(c, (list, tuple)) and len(c) >= 2 and c[0] is not None and isinstance(c[1], (int, float)) and math.isfinite(c[1])]
        if not cs:
            return self._impasse(objetivo, "sem_candidato", [])
        cs = sorted(cs, key=lambda c: c[1], reverse=True)
        topo = cs[0]
        rivais = [c for c in cs[1:] if topo[1] - c[1] <= self.margem]
        nomes = {c[0] for c in [topo] + rivais}
        if any(len(c) >= 3 and c[2] in nomes for c in [topo] + rivais):
            return self._impasse(objetivo, "conflito", sorted(map(str, nomes)))
        if rivais:
            return self._impasse(objetivo, "empate", sorted(map(str, nomes)))
        return {"estado": "decidido", "objetivo": objetivo, "escolha": topo[0], "tipo": "hipotese"}

    def _impasse(self, objetivo, motivo, envolvidos):
        if any(s["objetivo"] == objetivo for s in self.pilha):
            return {"estado": "laco", "objetivo": objetivo, "motivo": motivo}
        if len(self.pilha) >= self.prof:
            return {"estado": "fundo_demais", "objetivo": objetivo, "motivo": motivo}
        tarefa = {"sem_candidato": "procurar em outra fonte", "empate": "achar o que distingue", "conflito": "achar qual dos dois tem prova"}[motivo]
        s = {"objetivo": objetivo, "motivo": motivo, "envolvidos": envolvidos[:10], "tarefa": tarefa, "nivel": len(self.pilha)}
        self.pilha.append(s)
        return dict(s, estado="impasse")

    def resolver(self, objetivo, resultado, provas=0):
        """Resolver um nível tira também o que estava acima dele (Soar). Devolve a regra proposta, ou None."""
        i = next((n for n, s in enumerate(self.pilha) if s["objetivo"] == objetivo), None)
        if i is None:
            return None
        s = self.pilha[i]
        del self.pilha[i:]
        if resultado is None or not isinstance(provas, int) or isinstance(provas, bool) or provas < 1:
            self.falhou(objetivo)
            return None
        r = {"se": s["objetivo"], "motivo": s["motivo"], "entao": resultado, "provas": provas, "estado": "hipotese", "origem": "impasse_resolvido"}
        self.tent.pop(objetivo, None)
        self.regras.append(r)
        if len(self.regras) > self.max_regras:
            self.regras.pop(0)
        return r

    def falhou(self, objetivo):
        self.tent[objetivo] = self.tent.get(objetivo, 0) + 1
        if self.tent[objetivo] >= self.max_tent:
            self.largados.add(objetivo)
            self.pilha = [s for s in self.pilha if s["objetivo"] != objetivo]
            return "largado"
        return "tentar_de_novo"


# ------------------------------------------------------------------ P20
def _h(p):
    return 0.0 if p <= 0.0 or p >= 1.0 else -(p * math.log2(p) + (1 - p) * math.log2(1 - p))


class VerificadorInformacao:
    """Crença na hipótese por Bayes. Escolhe o teste de maior ganho de informação por custo, em fonte ainda não usada: fonte repetida não é prova nova.
    Duas fontes distintas a favor são o mínimo para "sustentada", e isso ainda é só CANDIDATO. Assunto sobre si mesmo é recusado: a verdade sobre ele vem da
    estrutura medida e do Douglas, nunca de livro. Interesse por tema = progresso (entropia caindo): o tema que só dá chiado perde interesse."""
    ALTA, BAIXA = 0.9, 0.1

    def __init__(self, min_ganho=0.01, maximo=20000):
        self.min_ganho, self.maximo = _lim(min_ganho), max(1, int(maximo))
        self.h, self.tema = {}, {}

    def abrir(self, hid, tema=None, priori=0.5, sobre_si=False):
        if hid is None:
            return None
        hid = str(hid)
        if hid not in self.h:
            self.h[hid] = {"p": _lim(priori, 0.01, 0.99, 0.5), "fontes": set(), "a_favor": set(), "contra": set(), "tema": str(tema), "sobre_si": bool(sobre_si), "estado": "recusada_sobre_si" if sobre_si else "incerta"}
            if len(self.h) > self.maximo:
                del self.h[next(iter(self.h))]
        return self.h[hid]

    @staticmethod
    def ganho(p, sens, esp):
        """Ganho esperado de informação, em bits."""
        pos = p * sens + (1 - p) * (1 - esp)
        if pos <= 0.0 or pos >= 1.0:
            return 0.0
        return max(0.0, _h(p) - pos * _h(p * sens / pos) - (1 - pos) * _h(p * (1 - sens) / (1 - pos)))

    def escolher_teste(self, hid, testes):
        """testes: lista de {"nome", "fonte", "sens", "esp", "custo"}. None quando nada informa mais, ou quando é recusada."""
        e = self.h.get(str(hid))
        if not e or e["sobre_si"] or e["estado"] != "incerta":
            return None
        melhor, nota = None, 0.0
        for t in testes or []:
            if not isinstance(t, dict) or t.get("fonte") is None or t["fonte"] in e["fontes"]:
                continue
            g = self.ganho(e["p"], _lim(t.get("sens"), padrao=0.5), _lim(t.get("esp"), padrao=0.5))
            n = g / max(0.01, _num(t.get("custo"), 1.0))
            if g >= self.min_ganho and n > nota:
                melhor, nota = t, n
        return melhor

    def atualizar(self, hid, teste, resultado):
        """resultado True, False, ou None quando o teste não pôde rodar: None não muda a crença nem gasta a fonte."""
        e = self.h.get(str(hid))
        if not e or e["sobre_si"] or resultado not in (True, False) or not isinstance(teste, dict) or teste.get("fonte") is None or teste["fonte"] in e["fontes"]:
            return e["estado"] if e else None
        sens, esp = _lim(teste.get("sens"), 0.01, 0.99, 0.5), _lim(teste.get("esp"), 0.01, 0.99, 0.5)
        antes = _h(e["p"])
        l1, l0 = (sens, 1 - esp) if resultado else (1 - sens, esp)
        e["p"] = max(1e-4, min(1 - 1e-4, e["p"] * l1 / (e["p"] * l1 + (1 - e["p"]) * l0)))
        e["fontes"].add(teste["fonte"])
        if resultado and l1 > l0:
            e["a_favor"].add(teste["fonte"])
        elif not resultado and l0 > l1:
            e["contra"].add(teste["fonte"])
        self._progresso(e["tema"], antes - _h(e["p"]))
        if e["p"] >= self.ALTA and len(e["a_favor"]) >= 2:
            e["estado"] = "sustentada"
        elif e["p"] <= self.BAIXA:
            e["estado"] = "enfraquecida"
        return e["estado"]

    def _progresso(self, tema, delta):
        s = self.tema.setdefault(tema, [])
        s.append(delta)
        del s[:-40]

    def interesse(self, tema):
        """0 a 1. Tema sem dado tem interesse médio: ainda não se sabe."""
        s = self.tema.get(str(tema))
        if not s:
            return 0.5
        return _lim(0.5 + sum(s[-10:]) / len(s[-10:]))


# ------------------------------------------------------------------ P21
class ImaginacaoGemea:
    """Modelo do mundo por contagem de transições vistas. Simula dois mundos com o MESMO acaso (rede gêmea): a diferença vem só da ação trocada.
    Só visita estados observados; ação nunca vista interrompe a simulação em vez de inventar. Tudo é simulação, nunca evidência."""
    def __init__(self, maximo=50000):
        self.t, self.r, self.n, self.maximo = {}, {}, 0, max(1, int(maximo))

    def observar(self, estado, acao, prox, recompensa=0.0):
        if estado is None or acao is None or prox is None or self.n >= self.maximo:
            return False
        c = self.t.setdefault((str(estado), str(acao)), {})
        c[str(prox)] = c.get(str(prox), 0) + 1
        v = self.r.setdefault(str(prox), [0.0, 0])
        v[0] += _lim(recompensa, -1.0, 1.0)
        v[1] += 1
        self.n += 1
        return True

    def _passo(self, s, a, u):
        c = self.t.get((s, a))
        if not c:
            return None
        tot, acum = sum(c.values()), 0.0
        for prox in sorted(c):      # ordem fixa: mesmo u + mesma distribuição = mesmo destino
            acum += c[prox] / tot
            if u <= acum:
                return prox
        return prox

    def _rolar(self, s, acoes, us):
        cam, ret = [s], 0.0
        for a, u in zip(acoes, us):
            p = self._passo(cam[-1], str(a), u)
            if p is None:
                return cam, ret, False
            cam.append(p)
            v = self.r.get(p, (0.0, 1))
            ret += v[0] / max(1, v[1])
        return cam, ret, True

    def contrafactual(self, estado, factual, alternativa, n=50, semente=0, horizonte=20):
        """Devolve o quanto trocar a ação muda o desfecho, em cada mundo sorteado (responsabilidade causal, 0 a 1), e a diferença de retorno."""
        f, a = list(factual or [])[: horizonte], list(alternativa or [])[: horizonte]
        if estado is None or not f or not a:
            return {"status": "sem_material", "tipo": "simulacao"}
        r, muda, dif, validos, m = random.Random(semente), 0, 0.0, 0, max(1, min(int(_num(n, 50)), 1000))
        for _ in range(m):
            us = [r.random() for _ in range(max(len(f), len(a)))]
            cf, rf, okf = self._rolar(str(estado), f, us)
            ca, ra, oka = self._rolar(str(estado), a, us)
            if not okf or not oka:
                continue
            validos += 1
            muda += cf[-1] != ca[-1]
            dif += ra - rf
        if not validos:
            return {"status": "desconhecido", "tipo": "simulacao"}
        return {"status": "ok", "responsabilidade": muda / validos, "dif_retorno": dif / validos, "mundos": validos, "tipo": "simulacao"}

    def imaginar(self, estado, rnd, horizonte=5):
        """Passeio pelo modelo. Só caminha por transições que foram vistas."""
        s, cam = str(estado), [str(estado)]
        for _ in range(max(0, min(int(_num(horizonte, 5)), 50))):
            acoes = sorted(a for (e, a) in self.t if e == s) if len(self.t) < 500 else sorted(a for (e, a) in rnd.sample(list(self.t), 500) if e == s)
            if not acoes:
                break
            s = self._passo(s, rnd.choice(acoes), rnd.random())
            cam.append(s)
        return {"caminho": cam, "tipo": "simulacao"}


# ------------------------------------------------------------------ P22
class ConstrutorRestricoes:
    """Wave Function Collapse em N dimensões: aprende quais peças podem ficar lado a lado e monta algo novo que respeita todas as vizinhanças vistas.
    Peça nunca vista não aparece. Contradição recomeça, com teto; se não der, diz que não deu."""
    def __init__(self):
        self.viz, self.freq = {}, {}      # viz[eixo][peça] = peças permitidas depois dela nesse eixo

    def aprender(self, exemplo):
        """Sequência (lista) ou grade {coordenada(tupla): peça}."""
        if isinstance(exemplo, (list, tuple)):
            exemplo = {(i,): p for i, p in enumerate(exemplo)}
        if not isinstance(exemplo, dict):
            return 0
        n = 0
        for c, p in exemplo.items():
            if p is None or not isinstance(c, tuple):
                continue
            self.freq[p] = self.freq.get(p, 0) + 1
            for eixo in range(len(c)):
                q = exemplo.get(c[:eixo] + (c[eixo] + 1,) + c[eixo + 1:])
                if q is not None:
                    self.viz.setdefault(eixo, {}).setdefault(p, set()).add(q)
                    n += 1
        return n

    def _vizinhas(self, c, forma):
        for e in range(len(forma)):
            if c[e] + 1 < forma[e]:
                yield c[:e] + (c[e] + 1,) + c[e + 1:], e, True
            if c[e] > 0:
                yield c[:e] + (c[e] - 1,) + c[e + 1:], e, False

    def _propagar(self, w, inicio, forma):
        fila = list(inicio)
        while fila:
            c = fila.pop()
            for v, e, frente in self._vizinhas(c, forma):
                regra = self.viz.get(e, {})
                if frente:
                    ok = set().union(*(regra.get(p, ()) for p in w[c])) if w[c] else set()
                    novo = w[v] & ok
                else:
                    novo = {q for q in w[v] if regra.get(q, set()) & w[c]}
                if novo != w[v]:
                    w[v] = novo
                    if not novo:
                        return False
                    fila.append(v)
        return True

    def construir(self, forma, rnd, fixos=None, tentativas=20):
        """Devolve {"status": "ok", "grade": {...}, "tipo": "hipotese"} ou {"status": motivo}."""
        if not self.freq or not isinstance(forma, (list, tuple)) or not forma or any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in forma):
            return {"status": "sem_material"}
        forma, total = tuple(forma), 1
        for x in forma:
            total *= x
        if total > 4096 or len(forma) > 4:
            return {"status": "grande_demais"}
        if len(forma) > 1 and any(e not in self.viz for e in range(len(forma)) if forma[e] > 1):
            return {"status": "sem_exemplo_nesse_eixo"}
        fixos = dict(fixos or {})
        if any(not isinstance(c, tuple) or len(c) != len(forma) or any(not 0 <= c[e] < forma[e] for e in range(len(forma))) or p not in self.freq for c, p in fixos.items()):
            return {"status": "fixo_invalido"}
        coords = [()]
        for x in forma:
            coords = [c + (i,) for c in coords for i in range(x)]
        for _ in range(max(1, min(int(_num(tentativas, 20)), 100))):
            w = {c: set(self.freq) for c in coords}
            ok = True
            for c, p in fixos.items():
                w[c] = {p}
            if fixos and not self._propagar(w, list(fixos), forma):
                continue
            while ok:
                abertas = [c for c in coords if len(w[c]) > 1]
                if not abertas:
                    break
                menor = min(len(w[c]) for c in abertas)
                c = rnd.choice([x for x in abertas if len(w[x]) == menor])
                ps = sorted(w[c], key=str)
                w[c] = {rnd.choices(ps, weights=[self.freq[p] for p in ps])[0]}
                ok = self._propagar(w, [c], forma)
            if ok and all(len(w[c]) == 1 for c in coords) and self._propagar(w, coords, forma):
                return {"status": "ok", "grade": {c: next(iter(w[c])) for c in coords}, "tipo": "hipotese"}
        return {"status": "contradicao"}


# ------------------------------------------------------------------ P23
class MisturaConceitual:
    """Mistura de Turner e Fauconnier: acha o que dois quadros têm em comum (espaço genérico), projeta parte de cada um e aponta a TENSÃO, o papel em que eles
    discordam: é ali que pode nascer o novo. Todo valor do resultado vem de um dos dois quadros: nada é inventado aqui. O quadro é {papel: valor}."""
    def __init__(self, maximo=20000):
        self.vistos, self.maximo = set(), max(1, int(maximo))

    @staticmethod
    def _limpo(q):
        if not isinstance(q, dict):
            return {}
        return {str(k): str(v) for k, v in q.items() if k is not None and v is not None and str(k).strip() and str(v).strip()}

    def misturar(self, nome_a, a, nome_b, b, rnd):
        a, b = self._limpo(a), self._limpo(b)
        if not a or not b or nome_a is None or nome_b is None or str(nome_a) == str(nome_b):
            return {"status": "sem_material"}
        papeis = set(a) & set(b)
        iguais = sorted(p for p in papeis if a[p] == b[p])
        tensao = sorted(p for p in papeis if a[p] != b[p])
        vals = sorted((set(a.values()) & set(b.values())))
        if not papeis and not vals:
            return {"status": "sem_base"}
        k = tuple(sorted((str(nome_a), str(nome_b))))
        if k in self.vistos:
            return {"status": "repetido"}
        if len(self.vistos) >= self.maximo:      # bug do estresse: memória cheia deixava repetir a mesma mistura
            return {"status": "memoria_cheia"}
        self.vistos.add(k)
        res = {p: a[p] for p in iguais}
        origem = {p: "ambos" for p in iguais}
        for p in tensao:
            de = rnd.choice(("a", "b"))
            res[p], origem[p] = (a[p] if de == "a" else b[p]), str(nome_a if de == "a" else nome_b)
        for q, nome in ((a, nome_a), (b, nome_b)):
            for p in sorted(set(q) - papeis)[:6]:
                res[p], origem[p] = q[p], str(nome)
        nota = min(1.0, (len(papeis) + len(vals)) / 4.0) * (0.5 + 0.5 * (len(tensao) / max(1, len(papeis))))
        return {"status": "ok", "generico": iguais + vals, "tensao": tensao, "mistura": res, "origem": origem, "nota": nota, "de": k, "tipo": "hipotese"}


# ------------------------------------------------------------------ P24
class SubstratoEspontaneo:
    """Reservatório esparso: atividade que continua sem entrada e guarda eco do que passou. Um ganho regula sozinho a atividade para não morrer nem explodir.
    Serve de semente para o sonho (pulso aleatório, ideia do Douglas). Não produz conteúdo nem decide nada."""
    def __init__(self, n=64, conexoes=4, semente=0, vazamento=0.3, ruido=0.05, banda=(0.05, 0.3)):
        r = random.Random(semente)
        self.n, self.a, self.ruido, self.banda = max(2, min(int(_num(n, 64)), 500)), _lim(vazamento, 0.01, 1.0, 0.3), _lim(ruido), banda
        k = max(1, min(int(_num(conexoes, 4)), self.n))      # bug do estresse: conexoes 1e12 consumiu 20,6 GB de RAM do PC do Douglas
        self.pesos = [[(r.randrange(self.n), r.uniform(-1.0, 1.0)) for _ in range(k)] for _ in range(self.n)]
        self.x, self.g, self.r, self.t = [r.uniform(-0.1, 0.1) for _ in range(self.n)], 1.0, r, 0

    def passo(self, entrada=None):
        """entrada: {índice: valor} opcional. Devolve os índices acesos."""
        self.t += 1
        ent = {}
        if isinstance(entrada, dict):
            for k, v in entrada.items():
                if isinstance(k, int) and not isinstance(k, bool):
                    ent[k % self.n] = _lim(v, -1.0, 1.0)
        novo = []
        for i in range(self.n):
            s = sum(p * self.x[j] for j, p in self.pesos[i])
            novo.append((1 - self.a) * self.x[i] + self.a * math.tanh(self.g * s + ent.get(i, 0.0) + self.r.gauss(0.0, self.ruido)))
        self.x = novo
        acesos = [i for i, v in enumerate(self.x) if abs(v) > 0.5]
        frac = len(acesos) / self.n
        if frac < self.banda[0]:
            self.g = min(5.0, self.g * 1.02)
        elif frac > self.banda[1]:
            self.g = max(0.1, self.g * 0.98)
        return acesos

    def sugerir(self, itens, teto=3):
        """Mapeia a atividade do passo atual para itens da lista. A mesma atividade aponta para os mesmos itens."""
        itens = list(itens or [])
        if not itens:
            return []
        acesos = sorted(range(self.n), key=lambda i: -abs(self.x[i]))[: max(1, int(_num(teto, 3)))]
        return list(dict.fromkeys(itens[i % len(itens)] for i in acesos))


# ------------------------------------------------------------------ P25
class GeradorMundos:
    """Cria aventuras simuladas: grade com paredes, tesouro e regras próprias (gelo, espelho, vento, chave, energia curta). Todo mundo entregue tem solução
    provada por busca, e a energia nunca é menor que o caminho ótimo. Participante que falha ou devolve lixo perde, sem derrubar a mesa. O próximo mundo prefere
    as regras em que os programas perdem mais. Nada daqui vale como fato sobre o mundo real."""
    ACOES = {"cima": (0, -1), "baixo": (0, 1), "esquerda": (-1, 0), "direita": (1, 0)}
    REGRAS = ("gelo", "espelho", "vento", "chave", "energia_curta")

    def __init__(self):
        self.placar = {}      # (regras) -> [jogos, vitórias]

    def sortear_regras(self, rnd):
        combos = [tuple(r for i, r in enumerate(self.REGRAS) if b >> i & 1) for b in range(2 ** len(self.REGRAS))]
        pesos = []
        for c in combos:
            j, v = self.placar.get(c, (0, 0))
            pesos.append(1.0 if not j else 0.1 + 1.0 - v / j)
        return rnd.choices(combos, weights=pesos)[0]

    def gerar(self, rnd, lado=6, regras=None, tentativas=30):
        lado = max(3, min(int(_num(lado, 6)), 16))
        regras = self.sortear_regras(rnd) if regras is None else tuple(sorted(set(r for r in regras if r in self.REGRAS), key=self.REGRAS.index)) if isinstance(regras, (list, tuple, set)) else ()
        for _ in range(max(1, min(int(_num(tentativas, 30)), 100))):
            cel = [(x, y) for x in range(lado) for y in range(lado)]
            rnd.shuffle(cel)
            inicio, tesouro, chave, porta = cel[0], cel[1], cel[2], cel[3]
            densidade = rnd.uniform(0.05, 0.3)
            paredes = set(c for c in cel[4:] if rnd.random() < densidade)
            m = {"lado": lado, "regras": regras, "paredes": paredes, "inicio": inicio, "tesouro": tesouro, "vento": rnd.choice(list(self.ACOES)), "chave": chave if "chave" in regras else None, "porta": porta if "chave" in regras else None}
            otimo = self.resolver(m)
            if otimo is None or len(otimo) == 0:
                continue
            m["otimo"] = len(otimo)
            m["energia"] = len(otimo) + 2 if "energia_curta" in regras else 3 * len(otimo) + 5
            return dict(m, status="ok", tipo="simulacao")
        return {"status": "sem_mundo_com_saida", "tipo": "simulacao"}

    def _mover(self, m, x, y, chave, d):
        nx, ny = x + d[0], y + d[1]
        if not (0 <= nx < m["lado"] and 0 <= ny < m["lado"]) or (nx, ny) in m["paredes"] or ((nx, ny) == m["porta"] and not chave):
            return x, y, chave
        return nx, ny, chave or (nx, ny) == m["chave"]

    def passo(self, m, estado, acao):
        """estado = (x, y, tem_chave, t). As regras moram aqui, e o resolvedor usa a mesma função: o que ele prova é o que vale no jogo."""
        x, y, chave, t = estado
        if "espelho" in m["regras"] and acao in ("esquerda", "direita"):
            acao = "direita" if acao == "esquerda" else "esquerda"
        d = self.ACOES[acao]
        x2, y2, chave = self._mover(m, x, y, chave, d)
        if "gelo" in m["regras"]:
            while (x2, y2) != (x, y) and (x2, y2) != m["tesouro"]:      # desliza até bater; o tesouro segura
                x, y = x2, y2
                x2, y2, chave = self._mover(m, x, y, chave, d)
        if "vento" in m["regras"] and (t + 1) % 3 == 0 and (x2, y2) != m["tesouro"]:
            x2, y2, chave = self._mover(m, x2, y2, chave, self.ACOES[m["vento"]])
        return x2, y2, chave, t + 1

    def resolver(self, m):
        """Busca em largura; devolve a lista de ações do caminho mais curto, ou None se não há saída."""
        vento = "vento" in m["regras"]
        ini = (m["inicio"][0], m["inicio"][1], False, 0)
        fila, pai, i = [ini], {(ini[0], ini[1], False, 0): None}, 0
        while i < len(fila):
            e = fila[i]
            i += 1
            k0 = (e[0], e[1], e[2], e[3] % 3 if vento else 0)
            if (e[0], e[1]) == m["tesouro"]:
                k, cam = k0, []
                while pai[k] is not None:
                    k, a = pai[k]
                    cam.append(a)
                return cam[::-1]
            for a in self.ACOES:
                n = self.passo(m, e, a)
                k = (n[0], n[1], n[2], n[3] % 3 if vento else 0)
                if k not in pai:
                    pai[k] = (k0, a)
                    fila.append(n)
        return None

    def aventura(self, m, participante):
        """participante(observação) devolve o nome de uma ação. A observação é cópia: ele não mexe no mundo."""
        if not isinstance(m, dict) or m.get("status") != "ok" or not callable(participante):
            return {"status": "sem_mundo", "venceu": False, "tipo": "simulacao"}
        e, rastro, invalidas, erro = (m["inicio"][0], m["inicio"][1], False, 0), [m["inicio"]], 0, None
        for _ in range(m["energia"]):
            obs = {"pos": (e[0], e[1]), "tesouro": m["tesouro"], "tem_chave": e[2], "t": e[3], "energia": m["energia"] - e[3], "lado": m["lado"], "regras": list(m["regras"])}
            try:
                a = participante(obs)
            except Exception as ex:
                erro = repr(ex)[:120]
                break
            if not isinstance(a, str) or a not in self.ACOES:
                invalidas += 1
                e = (e[0], e[1], e[2], e[3] + 1)
                continue
            e = self.passo(m, e, a)
            rastro.append((e[0], e[1]))
            if (e[0], e[1]) == m["tesouro"]:
                break
        venceu = (e[0], e[1]) == m["tesouro"]
        p = self.placar.setdefault(m["regras"], [0, 0])
        p[0] += 1
        p[1] += venceu
        return {"status": "ok", "venceu": venceu, "passos": e[3], "otimo": m["otimo"], "eficiencia": m["otimo"] / e[3] if venceu and e[3] else 0.0, "invalidas": invalidas, "erro": erro, "rastro": rastro, "regras": m["regras"], "tipo": "simulacao"}
