"""As imagens do DOCX, sem reler o que já foi escrito. O `add_picture` do python-docx, a cada
figura, percorre o documento inteiro atrás de um id livre e refaz o hash de todas as imagens
anteriores: num livro de 900 páginas, minutos. Aqui o id é o número da figura, e a imagem
repetida se acha pelos bytes; o arquivo sai igual.

O python-docx pesa na abertura: o `escritor_docx` só importa este módulo na hora de escrever."""
from __future__ import annotations

from typing import Dict, Sequence

from docx import Document
from docx.image.image import Image
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.oxml.shape import CT_Inline
from docx.parts.image import ImagePart

from core.pagina import PaginaExtraida

from abbychess import epub


def documento_novo():
    """O documento do modelo padrão do python-docx, que não traz imagem nenhuma."""
    return Document()


class Imagens:
    def __init__(self, doc, paginas: Sequence[PaginaExtraida]):
        self.doc = doc
        self.otimizados = epub.pngs_otimizados(paginas)
        self.postas: Dict[bytes, tuple] = {}

    def por(self, run, png: bytes, largura: int, numero: int) -> None:
        """Põe no `run` a imagem da figura de `numero`, na `largura` pedida."""
        rid, imagem = self._parte(self.otimizados[png])
        cx, cy = imagem.scaled_dimensions(largura, None)
        run.element.add_drawing(CT_Inline.new_pic_inline(numero, rid, imagem.filename, cx, cy))

    def _parte(self, dados: bytes) -> tuple:
        """(o id da relação, a imagem) do recurso do pacote, um para cada imagem diferente."""
        if dados not in self.postas:
            imagem = Image.from_blob(dados)
            nome = PackURI(f"/word/media/image{len(self.postas) + 1}.{imagem.ext}")
            parte = ImagePart.from_image(imagem, nome)
            self.postas[dados] = (
                self.doc.part.relate_to(parte, RELATIONSHIP_TYPE.IMAGE), imagem)
        return self.postas[dados]
