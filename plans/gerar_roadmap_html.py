r"""Gera a versão HTML de um roadmap em Markdown, com as caixas de marcar clicáveis.

    python plans\gerar_roadmap_html.py                       # plans/roadmap-pagina-perfeita.md
    python plans\gerar_roadmap_html.py plans\outro.md        # o .html sai ao lado do .md

O .md é a fonte. No .html, clicar numa caixa guarda a marca no navegador (localStorage),
até o .md mudar e o .html ser gerado de novo. Só a biblioteca padrão: entende o Markdown
que os roadmaps usam (títulos, parágrafos, listas aninhadas, caixas, tabelas, blocos de
código, `código` e **negrito**), e nada mais.
"""
from __future__ import annotations

import hashlib
import html
import re
import sys
import unicodedata
from pathlib import Path

ITEM = re.compile(r"^( *)(-|\d+\.) (.*)$")
CAIXA = re.compile(r"^\[( |x)\] (.*)$")


def _inline(texto: str) -> str:
    """Escapa e aplica `código` e **negrito**."""
    # O código vira marcador antes do negrito, para que **`x`** e
    # **a `x` b** fechem o negrito por cima do código.
    codigos: list[str] = []

    def _guardar(m: re.Match) -> str:
        codigos.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codigos) - 1}\x00"

    esc = re.sub(r"`([^`]+)`", _guardar, texto)
    esc = html.escape(esc, quote=False)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
    return re.sub(r"\x00(\d+)\x00", lambda m: codigos[int(m.group(1))], esc)


def _ancora(titulo: str) -> str:
    base = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


class Conversor:
    def __init__(self, linhas: list[str]) -> None:
        self.linhas = linhas
        self.secao = ""
        self.ids: set[str] = set()
        self.sumario: list[tuple[int, str, str]] = []

    def _id_da_caixa(self, texto: str) -> str:
        semente = f"{self.secao}|{texto}"
        cid = "c" + hashlib.sha1(semente.encode("utf-8")).hexdigest()[:10]
        while cid in self.ids:
            cid += "x"
        self.ids.add(cid)
        return cid

    # -- blocos -------------------------------------------------------------
    def converter(self) -> str:
        saida, i = [], 0
        while i < len(self.linhas):
            html_do_bloco, i = self._bloco(i)
            saida.append(html_do_bloco)
        saida.append("</section>" if self.sumario else "")
        return "\n".join(s for s in saida if s)

    def _bloco(self, i: int) -> tuple[str, int]:
        linha = self.linhas[i]
        if not linha.strip():
            return "", i + 1
        if linha.startswith("#"):
            return self._titulo(linha), i + 1
        if linha.lstrip().startswith("```"):
            return self._codigo(i)
        if linha.startswith("|"):
            return self._tabela(i)
        m = ITEM.match(linha)
        if m:
            return self._lista(i, len(m.group(1)))
        return self._paragrafo(i)

    def _titulo(self, linha: str) -> str:
        nivel = len(linha) - len(linha.lstrip("#"))
        texto = linha[nivel:].strip()
        ancora = _ancora(texto)
        prefixo = ""
        if nivel == 2:
            prefixo = "</section>\n" if self.sumario else ""
            self.secao = texto
        if nivel in (2, 3):
            self.sumario.append((nivel, texto, ancora))
        abre = f'<section class="secao" id="s-{ancora}">\n' if nivel == 2 else ""
        progresso = '<span class="progresso"></span>' if nivel in (2, 3) else ""
        return (f"{prefixo}{abre}<h{nivel} id=\"{ancora}\">{_inline(texto)}{progresso}"
                f"</h{nivel}>")

    def _codigo(self, i: int) -> tuple[str, int]:
        recuo = len(self.linhas[i]) - len(self.linhas[i].lstrip())
        corpo, i = [], i + 1
        while i < len(self.linhas) and not self.linhas[i].lstrip().startswith("```"):
            corpo.append(self.linhas[i][recuo:])
            i += 1
        return f"<pre><code>{html.escape(chr(10).join(corpo))}</code></pre>", i + 1

    def _tabela(self, i: int) -> tuple[str, int]:
        linhas = []
        while i < len(self.linhas) and self.linhas[i].startswith("|"):
            linhas.append(self.linhas[i])
            i += 1
        celulas = [[c.strip() for c in l.strip().strip("|").split("|")] for l in linhas]
        cab, corpo = celulas[0], [c for c in celulas[1:] if not set("".join(c)) <= set("-: ")]
        th = "".join(f"<th>{_inline(c)}</th>" for c in cab)
        trs = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in l) + "</tr>"
                      for l in corpo)
        return f'<div class="tabela"><table><tr>{th}</tr>{trs}</table></div>', i

    def _paragrafo(self, i: int) -> tuple[str, int]:
        partes = []
        while i < len(self.linhas):
            linha = self.linhas[i]
            if (not linha.strip() or linha.startswith(("#", "|")) or ITEM.match(linha)
                    or linha.lstrip().startswith("```")):
                break
            partes.append(linha.strip())
            i += 1
        return f"<p>{_inline(' '.join(partes))}</p>", i

    # -- listas -------------------------------------------------------------
    def _lista(self, i: int, recuo: int) -> tuple[str, int]:
        ordenada = ITEM.match(self.linhas[i]).group(2) != "-"
        itens = []
        while i < len(self.linhas):
            m = ITEM.match(self.linhas[i])
            if not m or len(m.group(1)) != recuo:
                break
            conteudo, i = self._item(m.group(3), i + 1, recuo)
            itens.append(conteudo)
            i = self._depois_do_branco(i, recuo)
        tag = "ol" if ordenada else "ul"
        return f"<{tag}>{''.join(itens)}</{tag}>", i

    def _depois_do_branco(self, i: int, recuo: int) -> int:
        """Pula linhas em branco só se a lista continua depois delas."""
        j = i
        while j < len(self.linhas) and not self.linhas[j].strip():
            j += 1
        m = ITEM.match(self.linhas[j]) if j < len(self.linhas) else None
        return j if m and len(m.group(1)) == recuo else i

    def _item(self, texto: str, i: int, recuo: int) -> tuple[str, int]:
        corpo = [texto]
        filhos = []
        while i < len(self.linhas):
            linha = self.linhas[i]
            m = ITEM.match(linha)
            if m and len(m.group(1)) > recuo:
                sub, i = self._lista(i, len(m.group(1)))
                filhos.append(sub)
                continue
            if linha.lstrip().startswith("```") and len(linha) - len(linha.lstrip()) > recuo:
                bloco, i = self._codigo(i)
                filhos.append(bloco)
                continue
            if not linha.strip():
                j = i
                while j < len(self.linhas) and not self.linhas[j].strip():
                    j += 1
                if j < len(self.linhas) and len(self.linhas[j]) - len(self.linhas[j].lstrip()) > recuo:
                    i = j
                    continue
                break
            if m or len(linha) - len(linha.lstrip()) <= recuo:
                break
            alvo = filhos if filhos else None
            if alvo is not None:
                filhos.append(f"<p>{_inline(linha.strip())}</p>")
            else:
                corpo.append(linha.strip())
            i += 1
        texto = " ".join(corpo)
        m = CAIXA.match(texto)
        if not m:
            return f"<li>{_inline(texto)}{''.join(filhos)}</li>", i
        marcada, resto = m.group(1) == "x", m.group(2)
        cid = self._id_da_caixa(resto)
        feito = " checked" if marcada else ""
        return (f'<li class="tarefa"><label><input type="checkbox" id="{cid}" '
                f'data-md="{int(marcada)}"{feito}><span>{_inline(resto)}</span></label>'
                f"{''.join(filhos)}</li>"), i


ESTILO = """
:root{--fundo:#fbfaf7;--papel:#fff;--tinta:#1f2328;--fraco:#5c6370;--linha:#d9d6cf;
--destaque:#1d5c8f;--feito:#2f7d4f;--aberto:#b5530f;--codigo:#f1efe9}
@media (prefers-color-scheme:dark){:root{--fundo:#16181c;--papel:#1d2025;--tinta:#e3e5e8;
--fraco:#9aa1ab;--linha:#363a42;--destaque:#7fb6e6;--feito:#6cc28f;--aberto:#f0a060;--codigo:#2a2e35}}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--tinta);font:15px/1.55 system-ui,"Segoe UI",sans-serif}
nav{position:fixed;top:0;left:0;bottom:0;width:290px;overflow:auto;padding:1rem .8rem;
border-right:1px solid var(--linha);background:var(--papel);font-size:13px}
nav a{display:flex;justify-content:space-between;gap:.5rem;color:var(--tinta);text-decoration:none;
padding:.2rem .4rem;border-radius:4px}
nav a:hover{background:var(--codigo)}
nav a.n3{padding-left:1.3rem;color:var(--fraco)}
nav .cont{color:var(--fraco);font-variant-numeric:tabular-nums;white-space:nowrap}
nav .cont.zero{color:var(--feito)}
main{margin-left:290px;padding:1.5rem 2.5rem 4rem;max-width:1180px}
.barra{position:sticky;top:0;z-index:2;background:var(--fundo);padding:.6rem 0;
border-bottom:1px solid var(--linha);display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
.medidor{flex:1;min-width:200px;height:8px;background:var(--linha);border-radius:4px;overflow:hidden}
.medidor div{height:100%;background:var(--feito);width:0}
button{font:inherit;padding:.3rem .7rem;border:1px solid var(--linha);border-radius:5px;
background:var(--papel);color:var(--tinta);cursor:pointer}
button[aria-pressed=true]{border-color:var(--destaque);color:var(--destaque)}
h1{margin:.4rem 0 1rem;font-size:1.7rem}
h2{margin:2.2rem 0 .8rem;padding-top:.4rem;border-top:2px solid var(--linha);font-size:1.3rem}
h3{margin:1.6rem 0 .6rem;font-size:1.08rem}
h2,h3{display:flex;align-items:baseline;gap:.7rem;scroll-margin-top:3.5rem}
.progresso{font-size:.8rem;font-weight:500;color:var(--fraco)}
.progresso.aberto{color:var(--aberto)}.progresso.completo{color:var(--feito)}
code{background:var(--codigo);padding:.05rem .3rem;border-radius:3px;font-size:.9em}
pre{background:var(--codigo);padding:.7rem 1rem;border-radius:6px;overflow:auto}
pre code{background:none;padding:0}
.tabela{overflow-x:auto;margin:.8rem 0}
table{border-collapse:collapse;width:100%;background:var(--papel);font-size:14px}
th,td{border:1px solid var(--linha);padding:.4rem .55rem;text-align:left;vertical-align:top}
th{background:var(--codigo)}
ul,ol{padding-left:1.4rem}
li{margin:.25rem 0}
li.tarefa{list-style:none;margin-left:-1.4rem}
li.tarefa>label{display:flex;gap:.55rem;align-items:flex-start;cursor:pointer;padding:.2rem .35rem;
border-radius:5px}
li.tarefa>label:hover{background:var(--codigo)}
li.tarefa input{margin-top:.3rem;width:1.05rem;height:1.05rem;accent-color:var(--feito);flex:none}
li.tarefa.feita>label>span{color:var(--fraco)}
li.tarefa.mudada>label{outline:1px dashed var(--aberto)}
body.so-falta li.tarefa.feita{display:none}
body.so-falta .secao.sem-tarefa,body.so-falta .secao.completa{display:none}
@media (max-width:900px){nav{display:none}main{margin-left:0;padding:1rem}}
@media print{nav,.barra{display:none}main{margin:0}}
"""

SCRIPT = """
const CHAVE = 'roadmap:' + document.title + ':';
const memoria = new Map();
let guarda;
try { guarda = window.localStorage; guarda.getItem(CHAVE); }
catch (e) {  // file aberto como data: ou com o armazenamento bloqueado: só na memória
  guarda = {getItem: k => memoria.has(k) ? memoria.get(k) : null,
            setItem: (k, v) => memoria.set(k, v), removeItem: k => memoria.delete(k)};
}
const caixas = [...document.querySelectorAll('li.tarefa input')];
function aplicar(c){
  const li = c.closest('li');
  li.classList.toggle('feita', c.checked);
  li.classList.toggle('mudada', String(+c.checked) !== c.dataset.md);
}
function contar(raiz){
  const cs = [...raiz.querySelectorAll('li.tarefa input')];
  return [cs.filter(c => c.checked).length, cs.length];
}
function atualizar(){
  caixas.forEach(aplicar);
  const [f, t] = contar(document);
  document.querySelector('.medidor div').style.width = (t ? 100 * f / t : 0) + '%';
  document.getElementById('total').textContent = f + ' de ' + t + ' feitos';
  const mudadas = caixas.filter(c => String(+c.checked) !== c.dataset.md).length;
  document.getElementById('mudadas').textContent = mudadas ?
    mudadas + ' marca(s) só neste navegador' : '';
  document.querySelectorAll('h2, h3').forEach(h => {
    const raiz = h.tagName === 'H2' ? h.closest('section') : trechoDe(h);
    const [a, b] = contar(raiz);
    const p = h.querySelector('.progresso');
    p.textContent = b ? a + '/' + b : '';
    p.className = 'progresso' + (b ? (a === b ? ' completo' : ' aberto') : '');
    const link = document.querySelector('nav a[href="#' + h.id + '"] .cont');
    if (link) { link.textContent = b ? (b - a ? 'faltam ' + (b - a) : '✓') : '';
                link.className = 'cont' + (b && a === b ? ' zero' : ''); }
    if (h.tagName === 'H2') {
      raiz.classList.toggle('sem-tarefa', !b);
      raiz.classList.toggle('completa', b > 0 && a === b);
    }
  });
}
function trechoDe(h){
  const div = document.createElement('div');
  let n = h.nextElementSibling;
  while (n && !/^H[23]$/.test(n.tagName)) { div.appendChild(n.cloneNode(true)); n = n.nextElementSibling; }
  return div;
}
caixas.forEach(c => {
  const guardado = guarda.getItem(CHAVE + c.id);
  if (guardado !== null) c.checked = guardado === '1';
  c.addEventListener('change', () => {
    if (String(+c.checked) === c.dataset.md) guarda.removeItem(CHAVE + c.id);
    else guarda.setItem(CHAVE + c.id, c.checked ? '1' : '0');
    atualizar();
  });
});
const so = document.getElementById('so-falta');
so.addEventListener('click', () => {
  const ligado = document.body.classList.toggle('so-falta');
  so.setAttribute('aria-pressed', ligado);
});
document.getElementById('restaurar').addEventListener('click', () => {
  caixas.forEach(c => { guarda.removeItem(CHAVE + c.id); c.checked = c.dataset.md === '1'; });
  atualizar();
});
atualizar();
if (!caixas.length) document.querySelector('.barra').style.display = 'none';
"""


def gerar(md: Path) -> Path:
    linhas = md.read_text(encoding="utf-8").splitlines()
    conv = Conversor(linhas)
    corpo = conv.converter()
    titulo = next((l[2:].strip() for l in linhas if l.startswith("# ")), md.stem)
    sumario = "".join(
        f'<a class="n{n}" href="#{a}"><span>{_inline(t)}</span><span class="cont"></span></a>'
        for n, t, a in conv.sumario)
    pagina = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titulo)}</title><style>{ESTILO}</style></head>
<body><nav><strong>Sumário</strong>{sumario}</nav>
<main><div class="barra"><span id="total"></span><div class="medidor"><div></div></div>
<button id="so-falta" aria-pressed="false">Só o que falta</button>
<button id="restaurar" title="Volta às marcas do .md">Voltar ao .md</button>
<span id="mudadas" style="color:var(--aberto)"></span></div>
<p style="color:var(--fraco);font-size:13px">Gerado de <code>{html.escape(md.name)}</code> por
<code>plans/gerar_roadmap_html.py</code>. O .md é a fonte: marcas feitas aqui ficam só neste
navegador.</p>
{corpo}
</main><script>{SCRIPT}</script></body></html>
"""
    destino = md.with_suffix(".html")
    destino.write_text(pagina, encoding="utf-8", newline="\n")
    return destino


if __name__ == "__main__":
    origem = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name(
        "roadmap-pagina-perfeita.md")
    print(gerar(origem))
