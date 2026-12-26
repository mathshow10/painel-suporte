// Cartão do Painel de Suporte dentro da página do ticket: mostra a sugestão e, em conversa longa, um botão de resumo.
// Pergunta o estado ao painel (pelo background.js) de 10 em 10 segundos, só com a aba visível. O cartão nunca envia a
// resposta: "Colar" só põe o texto na caixa, e quem envia é você. O que muda de um sistema de tickets para outro está no
// sistema_tickets.js.
(function () {
  if (window.top !== window) return;                               // quadros dentro da página: ignora
  const RITMO = 10000, RITMO_RAPIDO = 2000;                        // rápido só enquanto o Gemini está trabalhando
  let estado = null, indice = 0, aba = "sugestao", aviso = "", recolhido = false, ocupado = false, relogio = 0, versao = 0, ultimaColagem = 0;
  let host = null, raiz = null;
  const LUGAR_PADRAO = { direita: 16, topo: 16 };                  // canto de cima, à direita
  let lugar = LUGAR_PADRAO, arrastando = false;

  const numero = () => SISTEMA.numeroDoTicket(location.pathname);
  const trabalhando = () => !!estado && (estado.estado === "preparando" || (estado.resumo && estado.resumo.estado === "fazendo"));

  function agendar() {
    clearTimeout(relogio);
    relogio = setTimeout(ciclo, trabalhando() ? RITMO_RAPIDO : RITMO);
  }

  function limpar() {
    estado = null; indice = 0; aba = "sugestao"; aviso = "";
    desenhar();
  }

  // Lê o ticket no próprio sistema, com o seu login. Guarda por alguns segundos para não pedir a cada consulta.
  let lido = { ticket: "", texto: "", t: 0 };
  async function lerTicket(ticket, agora) {
    if (!agora && lido.ticket === ticket && Date.now() - lido.t < RITMO - 1000) return lido.texto;
    let texto = "";
    try {
      const r = await fetch(SISTEMA.enderecoDoTicket(ticket), { cache: "no-store", signal: AbortSignal.timeout(8000) });
      if (r.ok) {
        const t = SISTEMA.converter(await r.json());
        if (t.id === ticket) texto = JSON.stringify(t);
      }
    } catch (e) { /* site fora ou formato diferente: sem cartão até a próxima tentativa */ }
    lido = { ticket, texto, t: Date.now() };
    return texto;
  }

  // acao: "estado" (não gasta Gemini), "gerar", "resumir" ou "usado"
  async function pedir(acao, selecao) {
    const ticket = numero();
    if (!ticket) return;
    const minha = ++versao;
    const texto = await lerTicket(ticket, acao === "gerar" || acao === "resumir");
    if (!texto) {                                                  // falha passageira: o que já está na tela continua
      if (acao !== "estado") throw new Error("não consegui ler o ticket");
      return;
    }
    const r = await chrome.runtime.sendMessage({ tipo: "cartao", acao, ticket: texto, selecao: String(selecao ?? "") });
    if (minha !== versao || ticket !== numero()) return;           // chegou tarde: já há um pedido mais novo ou outro ticket
    if (!r || !r.mostrar) return limpar();
    const novas = !estado || estado.opcoes.length !== r.opcoes.length || (r.opcoes[0] || {}).texto !== (estado.opcoes[0] || {}).texto;
    if (novas) indice = 0;
    estado = { ...r, ticket };
    desenhar();
  }

  async function ciclo() {
    try {
      if (estado && estado.ticket !== numero()) limpar();
      if (numero() && document.visibilityState === "visible" && !ocupado) await pedir("estado");
    } catch (e) {
      if (!chrome.runtime || !chrome.runtime.id) {                 // extensão recarregada: este script ficou velho
        if (host) host.remove();
        return;
      }
    }
    agendar();
  }

  async function acionar(acao, selecao) {
    if (ocupado) return;
    ocupado = true; aviso = "";
    try {
      await pedir(acao, selecao);
    } catch (e) {
      aviso = "Não consegui ler o ticket ou falar com o painel. Tente de novo ou recarregue a página (F5).";
      desenhar();
    }
    ocupado = false;
    agendar();
  }

  // --- colar na caixa de resposta ---------------------------------------------
  const ehCaixa = (e) => !!e && (e.isContentEditable || e.tagName === "TEXTAREA");
  function acharCaixa() {
    const a = document.activeElement;
    if (ehCaixa(a)) return { caixa: a };
    const caixas = [...document.querySelectorAll('[contenteditable="true"], textarea')].filter((e) => e.getClientRects().length);
    if (!caixas.length) return { erro: "Não achei a caixa de resposta nesta página." };
    // a caixa já nasce com a assinatura: só com ela, conta como vazia e a resposta entra em cima
    const conteudo = (caixas[0].tagName === "TEXTAREA" ? caixas[0].value : caixas[0].innerText).replace(/\s+/g, " ").trim();
    const vazia = caixas.length === 1 && SISTEMA.assinatura.test(conteudo);
    // com texto (ou mais de uma caixa) não dá para adivinhar o lugar
    return vazia ? { caixa: caixas[0] } : { erro: "Clique na caixa, onde a resposta deve entrar, e aperte Colar de novo." };
  }

  async function colar() {
    const op = estado && estado.opcoes[indice];
    if (!op || Date.now() - ultimaColagem < 1000) return;          // clique duplo não cola duas vezes
    if (estado.ticket !== numero()) return limpar();       // o site trocou de ticket sem recarregar
    const { caixa, erro } = acharCaixa();
    if (erro) { aviso = erro; return desenhar(); }
    const escolhida = op.texto;                                    // pelo texto: a posição muda quando chega outra versão
    ultimaColagem = Date.now();
    if (document.activeElement !== caixa) {
      caixa.focus();
      if (caixa.isContentEditable) getSelection().collapse(caixa.firstElementChild || caixa, 0);
      await new Promise((r) => setTimeout(r, 60));                 // o editor (ProseMirror) lê o cursor novo
    }
    const dt = new DataTransfer();
    dt.setData("text/plain", op.texto);
    if (op.html) dt.setData("text/html", op.html);
    const ev = new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true });
    caixa.dispatchEvent(ev);
    if (!ev.defaultPrevented) {                                    // campo comum: insere direto
      if (caixa.isContentEditable && op.html) document.execCommand("insertHTML", false, op.html);
      else document.execCommand("insertText", false, op.texto);
    }
    await acionar("usado", escolhida);
    aviso = "Colado. Revise antes de enviar.";
    desenhar();
  }

  // --- desenho ------------------------------------------------------------------
  const ESTILO = `
    :host { all: initial; position: fixed; z-index: 2147483000; opacity: .6; transition: opacity .15s; }
    :host(:hover), :host(:focus-within), :host(.arrastando) { opacity: 1; }
    .cartao { width: 280px; max-width: calc(100vw - 16px); max-height: min(45vh, 360px); display: flex; flex-direction: column; box-sizing: border-box; background: #1d1e21; color: #ececee; border: 1px solid #45474d;
      border-radius: 10px; box-shadow: 0 8px 28px rgba(0,0,0,.5); font: 12px/1.4 "Segoe UI", system-ui, sans-serif; }
    .topo { display: flex; align-items: center; gap: 8px; padding: 5px 6px 5px 10px; border-bottom: 1px solid #36383d;
      cursor: move; user-select: none; touch-action: none; }
    .topo b { flex: 1; font-weight: 600; }
    .recolhido .topo { border-bottom: 0; }
    .corpo { padding: 8px 10px; overflow-y: auto; color-scheme: dark; scrollbar-width: thin; }
    .texto { white-space: pre-wrap; overflow-wrap: anywhere; }
    .fraco { color: #a9abb2; font-size: 11px; margin-bottom: 4px; overflow-wrap: anywhere; }
    .aviso { color: #f3c46b; font-size: 11px; padding: 0 10px 6px; }
    .botoes { display: flex; flex-wrap: wrap; gap: 5px; padding: 6px 10px 8px; border-top: 1px solid #36383d; }
    button { font: inherit; color: #ececee; background: #33353a; border: 1px solid #4b4d54; border-radius: 6px; padding: 2px 8px; cursor: pointer; }
    button:hover:not(:disabled) { background: #40434a; }
    button:focus-visible { outline: 2px solid #8ab4f8; outline-offset: 1px; }
    button:disabled { opacity: .5; cursor: default; }
    button.forte { background: #ececee; color: #1d1e21; border-color: #ececee; font-weight: 600; }
    button.forte:hover:not(:disabled) { background: #fff; }
  `;
  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto != null) e.textContent = texto;                      // sempre texto puro: nada do ticket vira HTML aqui
    return e;
  }
  function botao(texto, acao, { forte = false, desligado = false, rotulo = "" } = {}) {
    const b = el("button", forte ? "forte" : "", texto);
    b.type = "button";
    b.disabled = desligado;
    if (rotulo) { b.title = rotulo; b.setAttribute("aria-label", rotulo); }
    b.addEventListener("mousedown", (e) => e.preventDefault());    // o cursor continua na caixa de resposta
    b.addEventListener("click", acao);
    return b;
  }

  // --- lugar na tela: arraste pela barra de cima; dois cliques nela voltam ao canto ---
  function posicionar() {
    if (!host || !host.isConnected) return;
    const { width, height } = host.getBoundingClientRect();        // nunca sai da tela, mesmo se a janela encolher
    host.style.right = Math.max(0, Math.min(lugar.direita, innerWidth - width)) + "px";
    host.style.top = Math.max(0, Math.min(lugar.topo, innerHeight - height)) + "px";
  }
  function guardarLugar() { chrome.storage.local.set({ cartaoLugar: lugar }); }

  function tornarArrastavel(barra) {
    barra.title = "Arraste para mover. Dois cliques voltam ao canto.";
    barra.addEventListener("mousedown", (e) => e.preventDefault());  // o cursor continua na caixa de resposta
    barra.addEventListener("dblclick", (e) => {
      if (e.target.closest("button")) return;
      lugar = LUGAR_PADRAO;
      guardarLugar();
      posicionar();
    });
    barra.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest("button")) return;
      const r = host.getBoundingClientRect();
      const inicio = { x: e.clientX, y: e.clientY, direita: innerWidth - r.right, topo: r.top };
      let moveu = false;
      arrastando = true;                                           // não redesenha no meio (a barra seria trocada)
      host.classList.add("arrastando");
      barra.setPointerCapture(e.pointerId);
      const mover = (m) => {
        if (!moveu && Math.hypot(m.clientX - inicio.x, m.clientY - inicio.y) < 4) return;
        moveu = true;
        lugar = { direita: inicio.direita - (m.clientX - inicio.x), topo: inicio.topo + (m.clientY - inicio.y) };
        posicionar();
      };
      const soltar = () => {
        barra.removeEventListener("pointermove", mover);
        arrastando = false;
        host.classList.remove("arrastando");
        if (moveu) {
          lugar = { direita: parseFloat(host.style.right), topo: parseFloat(host.style.top) };
          guardarLugar();
          desenhar();                                              // o que mudou enquanto você arrastava
        }
      };
      barra.addEventListener("pointermove", mover);
      barra.addEventListener("lostpointercapture", soltar, { once: true });
    });
  }
  window.addEventListener("resize", posicionar);

  function desenhar() {
    if (arrastando) return;
    if (!estado) { if (host) host.remove(); return; }
    if (!host) {
      host = document.createElement("div");
      raiz = host.attachShadow({ mode: "closed" });
    }
    // fora do <body>: o texto do cartão não entra no que o menu lê da página
    if (!host.isConnected) document.documentElement.appendChild(host);
    const rolagem = raiz.querySelector(".corpo") ? raiz.querySelector(".corpo").scrollTop : 0;
    const chave = aba + indice + estado.ticket;
    const cartao = el("div", "cartao" + (recolhido ? " recolhido" : ""));
    const topo = el("div", "topo");
    const situacao = { pronta: "Sugestão pronta", preparando: "Preparando a sugestão…", erro: "A sugestão falhou" }[estado.estado]
      || (estado.estado === "aguardando" ? `Sugestão automática em ${estado.falta} s` : "Painel de Suporte");
    topo.append(el("b", "", aba === "resumo" ? "Resumo da conversa" : situacao), botao(recolhido ? "▴" : "▾", () => {
      recolhido = !recolhido;
      chrome.storage.local.set({ cartaoRecolhido: recolhido });
      desenhar();
    }, { rotulo: recolhido ? "Abrir o cartão" : "Recolher o cartão" }));
    tornarArrastavel(topo);
    cartao.append(topo);
    if (!recolhido) {
      const corpo = el("div", "corpo"), botoes = el("div", "botoes");
      if (aba === "resumo") desenharResumo(corpo, botoes); else desenharSugestao(corpo, botoes);
      if (corpo.childNodes.length) cartao.append(corpo);
      if (aviso || estado.aviso) cartao.append(el("div", "aviso", aviso || estado.aviso));
      cartao.append(botoes);
    }
    raiz.replaceChildren(el("style", "", ESTILO), cartao);
    const novo = raiz.querySelector(".corpo");
    if (novo && desenhar.chave === chave) novo.scrollTop = rolagem;   // atualizar não pode tirar você do meio da leitura
    desenhar.chave = chave;
    posicionar();
  }

  function botaoResumo() {
    return botao(`Resumir (${estado.mensagens} mensagens)`, () => {
      aba = "resumo";
      const r = estado.resumo;
      if (r && r.estado !== "erro" && !r.antigo) return desenhar();   // já tem: só mostra
      desenhar();
      acionar("resumir");
    });
  }

  function desenharSugestao(corpo, botoes) {
    const n = estado.opcoes.length, op = estado.opcoes[indice], fazendo = estado.estado === "preparando";
    if (op) {
      if (estado.mensagens > 1) corpo.append(el("div", "fraco", `Leu a conversa (${estado.mensagens} mensagens).`));
      if (op.titulo) corpo.append(el("div", "fraco", op.titulo));
      corpo.append(el("div", "texto", op.texto));
      botoes.append(botao("Colar", colar, { forte: true }));
      if (n > 1) {
        const ir = (d) => () => { indice = (indice + d + n) % n; aviso = ""; desenhar(); };
        botoes.append(botao("‹", ir(-1), { rotulo: "Opção anterior" }), botao(`${indice + 1}/${n} ›`, ir(1), { rotulo: "Próxima opção" }));
      }
    }
    botoes.append(botao(fazendo ? "Escrevendo…" : op ? "Outra versão" : "Gerar agora", () => acionar("gerar"), { desligado: fazendo }));
    if (estado.pode_resumir) botoes.append(botaoResumo());
  }

  function desenharResumo(corpo, botoes) {
    const r = estado.resumo;
    if (!r || r.estado === "fazendo") corpo.append(el("div", "fraco", "Resumindo a conversa…"));
    else {
      if (r.antigo) corpo.append(el("div", "fraco", "Chegou mensagem nova depois deste resumo."));
      corpo.append(el("div", "texto", r.texto));
      if (r.antigo || r.estado === "erro") botoes.append(botao("Resumir de novo", () => acionar("resumir")));
    }
    botoes.append(botao("Voltar à sugestão", () => { aba = "sugestao"; aviso = ""; desenhar(); }));
  }

  chrome.storage.local.get(["cartaoRecolhido", "cartaoLugar"]).then((v) => {
    recolhido = !!v.cartaoRecolhido;
    if (v.cartaoLugar && Number.isFinite(v.cartaoLugar.direita) && Number.isFinite(v.cartaoLugar.topo)) lugar = v.cartaoLugar;
  }).catch(() => {}).finally(ciclo);
})();
