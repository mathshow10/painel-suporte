---
name: verify
description: Confere uma mudança no Painel de Suporte rodando os testes e usando o painel de verdade. Use antes de todo PR que muda atalhos, busca, IA, janela ou a extensão do Chrome. Não precisa para mudança só de texto ou documentação.
---

1. **Código e testes:** `python -m ruff check .` e `python -m pytest -q`. Se faltar algum dos dois, rode antes
   `python -m pip install -r requirements-dev.txt`. Os testes usam pasta temporária, teclado falso e internet
   bloqueada. Se a mudança não tem teste, crie um que falhe sem ela.
2. **Respostas:** `python painel_suporte.py --listar` e confira se o total e os atalhos fazem sentido.
3. **Uso de verdade, só no Windows:** abra `iniciar_painel_diagnostico.bat`, que mostra os erros. No Bloco de Notas,
   digite um `;atalho` e use **Tab**, que só cola. Nunca teste num ticket ou chat real: o **Enter** cola e envia.
4. **Extensão do Chrome:** se mudou, recarregue em `chrome://extensions` e teste o menu numa página de teste.
5. **Tente quebrar:** busca vazia, texto enorme, atalho que não existe, a mesma colagem duas vezes, extensão desligada.
6. **Conte o resultado:** o que rodou, o que apareceu e o que não deu para testar.

Se o painel já estiver aberto, não feche: pode estar em uso num atendimento. Também não abra uma segunda versão junto: as duas
responderiam ao mesmo `;atalho` e disputariam a porta do menu do Chrome. Nesse caso, pule os passos 3 e 4 e diga isso no resultado. Não apague nem edite a pasta `dados/`.
Chamada real à IA gasta a cota, então só faça se a mudança for na IA, e com texto inventado.
