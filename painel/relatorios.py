"""Arquivos gerados para consulta: a lista de atalhos em HTML e as buscas que não acharam resposta."""
from __future__ import annotations

import html as _html
import os
import time
from typing import Any

from . import ambiente
from .ambiente import IS_WIN
from .busca import filtrar_respostas
from .erros import registrar_erro
from .texto import remover_acentos

_MODELO_LISTA = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Atalhos do Painel de Suporte</title>
<style>
:root{--bg:#14161f;--card:#1e2130;--in:#282c3f;--tx:#f1f3f9;--mu:#9aa0b8;--ac:#e11d48}
@media (prefers-color-scheme: light){:root{--bg:#f5f6fa;--card:#fff;--in:#eceef5;--tx:#1b1d29;--mu:#5d6480}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:1000px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:26px 0 8px;color:var(--ac);text-transform:uppercase;letter-spacing:.04em}
.sub{color:var(--mu);margin:0 0 16px}
input{width:100%;padding:12px 14px;border-radius:10px;border:1px solid transparent;background:var(--in);color:var(--tx);font-size:16px}
input:focus{outline:2px solid var(--ac)}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:10px;overflow:hidden}
td{padding:8px 12px;border-top:1px solid var(--in);vertical-align:top}tr:first-child td{border-top:0}
td.a{font-weight:700;white-space:nowrap;color:var(--ac)}td.k{color:var(--mu);font-size:13px}
.teclas td.a{color:var(--tx)}.vazio{display:none;color:var(--mu);margin-top:20px}
@media (max-width:640px){td.k{display:none}}
</style></head><body><main>
<h1>Atalhos do Painel de Suporte</h1>
<p class="sub">__TOTAL__ respostas &middot; gerado em __DATA__ &middot; digite ; e o atalho em qualquer caixa de texto</p>
<input id="q" type="search" placeholder="Buscar por atalho, assunto ou palavra-chave..." autofocus>
<h2>Teclas do programa</h2>
<table class="teclas">__TECLAS__</table>
__GRUPOS__
<p class="vazio" id="vazio">Nada encontrado.</p>
</main>
<script>
const q=document.getElementById('q');
const norm=s=>s.normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();
function filtrar(){
  const t=norm(q.value).split(/\s+/).filter(Boolean);let achou=0;
  document.querySelectorAll('section.grupo').forEach(g=>{
    let vis=0;
    g.querySelectorAll('tr').forEach(r=>{const ok=t.every(x=>norm(r.textContent).includes(x));r.style.display=ok?'':'none';if(ok)vis++;});
    g.style.display=vis?'':'none';achou+=vis;
  });
  document.getElementById('vazio').style.display=achou?'none':'block';
}
q.addEventListener('input',filtrar);
</script></body></html>"""


def gerar_lista_atalhos(respostas: list[dict[str, object]], cfg: dict[str, Any]) -> str:
    """Cria lista_atalhos.html (agrupada por categoria, com busca) e devolve o caminho."""
    esc = _html.escape
    teclas = [
        (str(cfg.get("gatilho", ";")) + "atalho", "Em qualquer caixa de texto: abre a lista. Enter cola (e envia), Tab só cola, Esc cancela"),
        (str(cfg.get("atalho_salvar", "")).upper(), "Guarda o texto escrito no ticket como nova resposta"),
        (str(cfg.get("atalho_melhorar", "")).upper(), "Melhora o texto selecionado com o Gemini (Enter cola, Esc descarta)"),
        (str(cfg.get("atalho_sugerir", "")).upper(), "Lê a mensagem do jogador selecionada e sugere a resposta certa (clique na caixa de resposta e Enter)"),
        (str(cfg.get("atalho_resumo", "")).upper(), "Resume o ticket em português simples"),
        (str(cfg.get("atalho_reporte", "")).upper(), "Copia o reporte de bug para o Discord (Tab = versão resumida)"),
        ("Botão direito › Painel" if cfg.get("menu_porta") else "", "No Chrome: as mesmas funções acima pelo menu (extensão da pasta extensao_chrome)"),
    ]
    linhas_teclas = "".join(f'<tr><td class="a">{esc(a)}</td><td>{esc(d)}</td></tr>' for a, d in teclas if a.strip())
    grupos: dict[str, list[dict[str, object]]] = {}
    for r in respostas:
        grupos.setdefault(str(r.get("categoria", "Outras")), []).append(r)
    blocos = []
    for cat in sorted(grupos, key=lambda c: remover_acentos(c)):
        itens = sorted(grupos[cat], key=lambda r: remover_acentos(str(r.get("atalho", ""))))
        linhas = "".join(
            f'<tr><td class="a">;{esc(str(r.get("atalho", "")))}</td><td>{esc(str(r.get("titulo", "")))}</td>'
            f'<td class="k">{esc(", ".join(str(k) for k in r.get("palavras_chave", [])))}</td></tr>'  # type: ignore
            for r in itens)
        blocos.append(f'<section class="grupo"><h2>{esc(cat)} ({len(itens)})</h2><table>{linhas}</table></section>')
    pagina = (_MODELO_LISTA.replace("__TOTAL__", str(len(respostas))).replace("__DATA__", time.strftime("%d/%m/%Y %H:%M"))
              .replace("__TECLAS__", linhas_teclas).replace("__GRUPOS__", "".join(blocos)))
    with open(ambiente.ARQUIVO_LISTA, "w", encoding="utf-8") as f:
        f.write(pagina)
    return ambiente.ARQUIVO_LISTA


def abrir_lista_atalhos(respostas: list[dict[str, object]], cfg: dict[str, Any]) -> str:
    caminho = gerar_lista_atalhos(respostas, cfg)
    try:
        if IS_WIN:
            os.startfile(caminho)  # type: ignore[attr-defined]
        else:
            import webbrowser
            webbrowser.open("file://" + caminho)
    except Exception:
        registrar_erro("abrir_lista_atalhos")
    return caminho


_ULTIMO_REGISTRO: dict[str, float] = {}


def registrar_busca_sem_resultado(termo: str, origem: str, minimo: int = 3) -> bool:
    """Anota (em CSV, abre no Excel) algo que foi procurado e não existe na biblioteca."""
    termo = " ".join(termo.split())
    chave = remover_acentos(termo)
    if len(chave) < minimo:
        return False
    agora = time.time()
    if agora - _ULTIMO_REGISTRO.get(chave, 0) < 60:  # a mesma busca repetida em 1 min conta uma vez
        return False
    _ULTIMO_REGISTRO[chave] = agora
    try:
        import csv
        novo = not os.path.exists(ambiente.ARQUIVO_SEM_RESULTADO)
        with open(ambiente.ARQUIVO_SEM_RESULTADO, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            if novo:
                w.writerow(["data_hora", "origem", "termo"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), origem, termo])
        return True
    except Exception:
        registrar_erro("registrar_busca_sem_resultado")
        return False


def resumir_buscas_sem_resultado(respostas: list[dict[str, object]], dias: int | None = 7) -> list[dict[str, Any]]:
    """Agrupa por termo e mostra só o que AINDA não tem resposta (as que você já criou somem da lista)."""
    import csv
    from datetime import datetime, timedelta
    if not os.path.exists(ambiente.ARQUIVO_SEM_RESULTADO):
        return []
    limite = datetime.now() - timedelta(days=dias) if dias else None
    grupos: dict[str, dict[str, Any]] = {}
    try:
        with open(ambiente.ARQUIVO_SEM_RESULTADO, encoding="utf-8-sig", newline="") as f:
            for linha in csv.DictReader(f, delimiter=";"):
                try:
                    quando = datetime.strptime(linha["data_hora"], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    continue
                if limite and quando < limite:
                    continue
                termo = (linha.get("termo") or "").strip()
                chave = remover_acentos(termo)
                if not chave:
                    continue
                g = grupos.setdefault(chave, {"termo": termo, "vezes": 0, "ultima": quando, "origens": set()})
                g["vezes"] += 1
                g["ultima"] = max(g["ultima"], quando)
                g["origens"].add(linha.get("origem") or "")
    except Exception:
        registrar_erro("resumir_buscas_sem_resultado")
        return []
    lista = [g for g in grupos.values() if not filtrar_respostas(respostas, g["termo"])]
    lista.sort(key=lambda g: (-g["vezes"], -g["ultima"].timestamp()))
    return lista
