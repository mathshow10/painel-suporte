// Tudo o que depende do SEU sistema de tickets fica aqui (e o endereço, também no manifest.json).
// O endereço e o formato abaixo são inventados: troque pelos do sistema que você usa.
// Carregado no cartao.js (dentro da página) e no background.js.
const SISTEMA = {
  site: "https://tickets.exemplo.com",
  paginaDaFila: "https://tickets.exemplo.com/tickets",
  paginaDasDenuncias: "https://tickets.exemplo.com/denuncias",

  // Endereços que devolvem { "total": 12 }
  totalDaFila: "/api/tickets?status=aberto,pendente&por_pagina=1",
  totalDeDenuncias: "/api/denuncias?status=pendente&por_pagina=1",

  // Número do ticket no endereço da página ("" = esta página não é de um ticket)
  numeroDoTicket: (caminho) => (caminho.match(/^\/tickets\/(\d+)/) || [])[1] || "",

  // Endereço que devolve o ticket com TODAS as mensagens (a página pode mostrar só as primeiras)
  enderecoDoTicket: (numero) => `/api/tickets/${numero}`,

  // Resposta do seu sistema -> formato que o painel entende. Mensagens da mais antiga para a mais nova; a 1ª abre o ticket.
  // Não inclua nome nem e-mail do jogador: o painel não precisa deles.
  converter: (t) => ({
    id: String(t.id),
    titulo: String(t.titulo || ""),
    status: String(t.status || ""),                  // o cartão só aparece em "aberto" e "pendente"
    mensagens: t.mensagens.map((m) => ({
      equipe: !!m.da_equipe,
      interna: !!m.nota_interna,                     // nota interna: entra no resumo, nunca na sugestão
      html: String(m.html || ""),
      anexos: (m.anexos || []).length,
      data: new Date(m.criada_em).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }),
    })),
  }),

  // Assinatura que já vem escrita na caixa de resposta: só com ela, a caixa conta como vazia
  assinatura: /^(Atenciosamente,? Painel de Suporte)?$/i,
};
