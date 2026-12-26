"""Texto mostrado por ``python painel_suporte.py --help``."""

AJUDA = """
=============================================================================
  PAINEL DE SUPORTE — Painel de respostas + EXPANSOR GLOBAL
=============================================================================

COMO USAR (Windows)
  1. Dê dois cliques em  iniciar_painel.vbs  (abre sem a janela preta).
  2. Minimize ou feche (X): ele continua rodando na bandeja, ao lado do relógio.
     Clique no ícone para reabrir; botão direito > Sair para encerrar.
  3. Em QUALQUER caixa de texto (ticket no navegador, chat...) digite ; e o
     atalho, por exemplo  ;morte  — abre uma lista de sugestões perto do cursor:

        ↑ ↓     escolhe a resposta
        Enter   cola e ENVIA (se "Enviar automaticamente" estiver ligado)
        Tab     cola SEM enviar (para revisar/editar antes)
        Esc     cancela
        (também dá para clicar numa sugestão)

GUARDAR RESPOSTAS NOVAS
  No ticket, escreva a resposta e aperte CTRL+F9 (muda em config_painel.json). O programa copia o
  texto, tira o "Olá, Nome!" e a assinatura e abre "Nova resposta" já preenchida — só escolher o ;atalho.
  O painel tem "Buscas sem resultado": o que você procurou e ainda não existe na biblioteca.

MELHORAR UM TEXTO COM IA (Gemini)
  Escreva o rascunho no ticket, SELECIONE-O e aperte CTRL+F10 (sem seleção, pega o campo inteiro). O programa
  manda o rascunho ao Gemini junto com as regras e as respostas mais parecidas do seu acervo e mostra a versão
  melhorada numa caixinha perto do cursor (sem tirar o foco do ticket): ENTER troca o rascunho por ela, ESC descarta.
  Se apertar Enter antes de ela aparecer, cola assim que o Gemini responder. A chave fica em gemini_api_key
  (config_painel.json). E-mails e números longos são trocados por marcadores antes de enviar.

SUGERIR A RESPOSTA CERTA (Gemini + acervo + wiki)
  No ticket, SELECIONE a mensagem do jogador (triplo clique) e aperte CTRL+F11. Aparecem até 3 respostas do acervo,
  da mais provável para a menos. Se a busca local tiver certeza, mostra na hora SEM gastar o Gemini (TAB = perguntar a
  ele mesmo assim). Clique na caixa de resposta do ticket e aperte ENTER para colar a marcada (↑ ↓ troca, ESC cancela). Se nenhuma serve, o programa consulta a wiki do jogo (guardada no PC; config "wiki_jogo_url") e,
  se ela não tiver nada, a wiki externa (config "wikis"), e monta um rascunho novo para você conferir. Dica: depois de ajustar o rascunho, CTRL+F9 guarda o texto como nova resposta do acervo.

RESUMO DO TICKET
  Com o ticket aberto, aperte CTRL+F8 (usa o que estiver selecionado; sem seleção, lê a página). Aparece um resumo curto
  em português simples, em texto corrido (sem tópicos nem dois pontos), contando o pedido, os detalhes, o que já foi
  respondido e o que falta. Esc ou qualquer tecla fecha.

REPORTE DE BUG PARA O DISCORD
  Com o ticket aberto, aperte CTRL+F7. Já fica copiado "Ticket: número / Jogador: nome" + a mensagem original do
  jogador (como está no ticket). TAB troca para uma versão resumida com as suas palavras (Gemini) e TAB de novo volta.
  Crie o post no Discord e cole com Ctrl+V; os detalhes extras (OBS, GM: ...) você completa. Esc ou qualquer tecla fecha.
  Se o jogador fizer DUAS perguntas, o Ctrl+F11 oferece como 1ª opção as duas respostas juntas ("＋ ;a + ;b").

CARTÃO NA PÁGINA DO TICKET (extensão do Chrome)
  Mostra a sugestão para a conversa inteira. "Gerar agora" chama o Gemini, "Colar" põe o texto na caixa (nunca envia) e
  "Resumir" aparece em conversa longa. Arraste pela barra de cima. Ajuste o endereço do seu sistema em sistema_tickets.js.

OUTROS MODOS
  python painel_suporte.py pedirprint         copia a resposta para o Ctrl+V
  python painel_suporte.py --listar         lista todos os atalhos
  python painel_suporte.py --sem-expansor   abre só o painel de busca
  python painel_suporte.py --minimizado     abre já na bandeja do sistema
  python painel_suporte.py --console        mantém a janela preta (para ver erros)
  python painel_suporte.py --teclas         diagnóstico: mostra o nome das teclas
  python painel_suporte.py --lista          abre a lista de atalhos (com busca) no navegador
  python painel_suporte.py --atualizar-wiki baixa/atualiza a wiki do jogo agora (--forcar baixa tudo de novo)

Se der qualquer erro, o programa mostra uma mensagem e grava os detalhes em dados/erro_painel.log.
=============================================================================
"""
