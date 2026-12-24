# Painel de Suporte (edição de demonstração)

Programa para Windows, em Python, que acelera o atendimento de tickets: `;atalho` em qualquer caixa de texto cola a resposta
pronta, e uma IA opcional sugere, melhora e resume. Respostas e tickets daqui são inventados. Tudo em português do Brasil.

## Onde está cada coisa
- `painel_suporte.py`: entrada. `painel/`: a lógica. `painel/ui/`: janela, caixinhas e bandeja (Tkinter).
- `extensao_chrome/`: menu do botão direito e ponte com a página do ticket.
- O `README.md` explica as decisões técnicas e o `docs/PRINCIPIOS.md`, como decidir. Mudou o comportamento: atualize o README.

## Como testar
- Na primeira vez: `python -m pip install -r requirements-dev.txt`.
- `python -m ruff check .` e `python -m pytest -q`: teclado e área de transferência falsos, internet bloqueada, pasta temporária.
- `python painel_suporte.py --listar` mostra as respostas sem abrir a janela.
- O código precisa funcionar no Python 3.9 e passar no Linux sem tela: o GitHub Actions confere os dois.

## Regras do código
- O hook do teclado devolve `True` ou `False` sempre: `None` bloqueia o teclado inteiro.
- O Tkinter só é usado na thread da janela. O resto manda mensagem pela fila.
- Espere soltar Ctrl, Shift e Alt antes de enviar teclas.
- E-mails e números longos viram marcadores antes de ir para a IA.
- A ponte com o Chrome escuta só em `127.0.0.1` e só aceita a extensão.

## Nunca
- Pôr aqui dado, nome, ticket, endereço ou texto de um sistema real. O repositório é público: exemplo é sempre inventado.
- Subir `dados/`, `relatorios/` ou chave de IA. Não apague nem edite `dados/`.
- Testar num ticket ou chat real: o Enter cola e envia. Use o Bloco de Notas e a tecla Tab.
- Fechar um painel que já está aberto: pode estar em uso.

## Git
- Toda mudança vai num branch, com PR, e só entra na `main` quando o dono aprovar. Nunca junte um PR por conta própria.
- Antes de cada PR: use a skill `verify`, rode `/code-review medium` e leia o diff inteiro procurando dado real ou pessoal.
- Commit e PR, inclusive a descrição, sem coautoria nem assinatura do Claude. Branch e título de PR dizem o que mudou, sem "claude".
- O autor do commit é sempre o dono do repositório. Antes do primeiro commit, confira `git config user.name` e `user.email`. O e-mail
  é sempre o que termina em `@users.noreply.github.com`: se faltar (comum em sessão na nuvem), procure-o com
  `git log --no-merges --format="%an <%ae>"`. Nunca use outro e-mail dele.
