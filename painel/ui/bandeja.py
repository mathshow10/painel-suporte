"""Ícone na bandeja do sistema."""
from __future__ import annotations

import queue
from typing import Callable

from .. import ambiente
from ..erros import registrar_erro
from ..sistema import importar_modulo
from .cores import ACCENT


class Bandeja:
    """Ícone na bandeja do sistema (ao lado do relógio) com menu. Usa pystray."""

    def __init__(self, fila: queue.Queue, obter_cfg: Callable[[], dict]) -> None:
        self.fila, self.obter_cfg, self.icon = fila, obter_cfg, None

    @staticmethod
    def _imagem(Image, ImageDraw, ImageFont):
        try:  # mesmo logo da extensão do Chrome; sem o arquivo, desenha um ícone simples
            return Image.open(ambiente.ARQUIVO_ICONE_PNG).convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            pass
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((2, 2, 62, 62), fill=ACCENT)
        try:
            d.text((32, 33), "P", fill="white", font=ImageFont.truetype("arialbd.ttf", 40), anchor="mm")
        except Exception:
            d.rectangle((24, 16, 30, 48), fill="white")
            d.rectangle((24, 16, 44, 24), fill="white")
            d.rectangle((38, 16, 44, 34), fill="white")
            d.rectangle((24, 30, 44, 36), fill="white")
        return img

    def iniciar(self) -> bool:
        try:
            pystray = importar_modulo("pystray", "pystray")
            importar_modulo("PIL", "pillow")
            from PIL import Image, ImageDraw, ImageFont  # type: ignore
            item, menu = pystray.MenuItem, pystray.Menu
            enviar = lambda nome: (lambda icon, it: self.fila.put(("tray", nome)))  # noqa: E731
            self.icon = pystray.Icon(
                "painel_suporte", self._imagem(Image, ImageDraw, ImageFont), "Painel de Suporte — Respostas",
                menu(
                    item("Abrir painel", enviar("abrir"), default=True),
                    item("Expansor ativo", enviar("expansor"), checked=lambda it: bool(self.obter_cfg()["expansor_ativo"])),
                    item("Enviar automaticamente", enviar("enviar"),
                         checked=lambda it: bool(self.obter_cfg()["enviar_automaticamente"])),
                    menu.SEPARATOR,
                    item("Sair", enviar("sair")),
                ),
            )
            self.icon.run_detached()
            return True
        except Exception:
            registrar_erro("bandeja")
            self.icon = None
            return False

    def atualizar(self) -> None:
        try:
            if self.icon:
                self.icon.update_menu()
        except Exception:
            pass

    def avisar(self, texto: str) -> None:
        try:
            if self.icon:
                self.icon.notify(texto, "Painel de Suporte")
        except Exception:
            pass

    def parar(self) -> None:
        try:
            if self.icon:
                self.icon.stop()
        except Exception:
            pass
