// Alertas do Windows: de 2 em 2 minutos pergunta ao sistema de tickets quantos itens estão esperando e avisa quando passa do
// limite. Só lê o total: não abre, não assume e não responde nada. Carregado pelo background.js, depois do sistema_tickets.js.
const MINUTOS = 2;
const ALERTAS = {
  fila:      { limite: 20, nome: "tickets esperando",   consulta: SISTEMA.totalDaFila,      pagina: SISTEMA.paginaDaFila },
  denuncias: { limite: 10, nome: "denúncias pendentes", consulta: SISTEMA.totalDeDenuncias, pagina: SISTEMA.paginaDasDenuncias },
};

// roda DENTRO da página (precisa ser autossuficiente); devolve só o número
async function totalNaPagina(endereco) {
  try {
    const r = await fetch(endereco, { cache: "no-store" });
    if (!r.ok) return { erro: "o site respondeu " + r.status };
    const { total } = await r.json();
    return typeof total === "number" ? { total } : { erro: "a resposta veio sem o total" };
  } catch (e) {
    return { erro: String(e) };
  }
}

// O pedido sai de uma aba aberta do site, que já está com o seu login
async function perguntarTotal(endereco) {
  let erro = "abra uma aba do sistema de tickets";
  for (const aba of await chrome.tabs.query({ url: SISTEMA.site + "/*", discarded: false })) {
    try {
      const [r] = await Promise.race([
        chrome.scripting.executeScript({ target: { tabId: aba.id }, func: totalNaPagina, args: [endereco] }),
        new Promise((_, falhar) => setTimeout(() => falhar(new Error("a aba não respondeu")), 10000)),
      ]);
      if (r && r.result && typeof r.result.total === "number") return r.result.total;
      erro = (r && r.result && r.result.erro) || "a aba não respondeu";
    } catch (e) {                                   // aba congelada ou em erro: tenta a próxima
      erro = String((e && e.message) || e);
    }
  }
  throw new Error(erro);
}

// Uma linha por alerta no texto do ícone (guardadas, porque o Chrome desliga e religa a extensão)
async function mostrarNoIcone(id, linha) {
  await chrome.storage.session.set({ ["icone_" + id]: linha });
  const chaves = Object.keys(ALERTAS).map((k) => "icone_" + k);
  const linhas = await chrome.storage.session.get(chaves);
  await chrome.action.setTitle({ title: ["Painel de Suporte", ...chaves.map((k) => linhas[k])].filter(Boolean).join("\n") });
}

async function verificarAlerta(id) {
  const a = ALERTAS[id], chave = "avisado_" + id;
  const hora = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  let total;
  try {
    total = await perguntarTotal(a.consulta);
  } catch (e) {                                     // sem aba do site, sem login ou site fora: tenta de novo na próxima
    return mostrarNoIcone(id, `Não consegui ver: ${a.nome} (${hora}): ${e.message}`);
  }
  await mostrarNoIcone(id, `${total} ${a.nome} (${hora})`);

  // avisa uma vez; só volta a avisar depois que o número cair para o limite ou menos
  const avisado = (await chrome.storage.session.get(chave))[chave];
  if (total <= a.limite) {
    if (!avisado) return;
    await chrome.storage.session.set({ [chave]: false });
    chrome.notifications.clear(id);
  } else if (!avisado) {
    await chrome.notifications.create(id, {
      type: "basic", iconUrl: "icone128.png", title: `${total} ${a.nome}`, message: "Clique aqui para abrir a página.",
      priority: 2, requireInteraction: true,        // fica na tela até você clicar ou fechar
    });
    await chrome.storage.session.set({ [chave]: true });
  }
}

chrome.alarms.onAlarm.addListener((alarme) => {
  if (ALERTAS[alarme.name]) return verificarAlerta(alarme.name);
});

chrome.notifications.onClicked.addListener(async (id) => {
  if (!ALERTAS[id]) return;
  chrome.notifications.clear(id);
  const { pagina } = ALERTAS[id];
  const [aba] = await chrome.tabs.query({ url: [pagina, pagina + "?*"] });   // com ou sem filtro no endereço
  if (!aba) return void chrome.tabs.create({ url: pagina });
  await chrome.tabs.update(aba.id, { active: true });
  await chrome.windows.update(aba.windowId, { focused: true });
});

// Só cria o alarme se ele não existir: este arquivo roda de novo sempre que o Chrome acorda a extensão, e recriar zeraria a contagem
(async () => {
  for (const id of Object.keys(ALERTAS)) {
    if (!(await chrome.alarms.get(id))) await chrome.alarms.create(id, { delayInMinutes: 1, periodInMinutes: MINUTOS });
  }
})();
