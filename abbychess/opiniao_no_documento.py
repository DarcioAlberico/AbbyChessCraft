"""A opinião do Gemma e a da camada do PDF no Documento (G-5 do `plans/plano-gemma.html`): o
colaborador do `ControladorDeVerificacao` que diz, para o glifo do cursor, quem lê outra coisa
na palavra dele, e aceita a sugestão pela mesma correção do F7.

- A opinião é a da última contagem do F7 (as `Desconhecida` com `sugestao`): nada de RAM nem
  de Ollama a mais.
- A palavra que mudou desde a contagem não recebe a sugestão velha (CA-G5.3), e a que tem glifo
  de lance não mostra nem aceita (CA-G5.4).
- A aceita pelo léxico que o Gemma lê diferente leva o realce forte de "a palavra desmente"
  (F-2), sem cor nova.

Sem Qt.
"""

from __future__ import annotations

from typing import List, Optional

from abbychess import camada, gemma
from abbychess import verificacao as vf

#: Por que a sugestão não vale para a palavra como ela está.
MUDOU, LANCE = "mudou", "lance"


class OpiniaoNoDocumento:
    def __init__(self, verificador):
        self.v = verificador
        #: As letras da página na contagem ({gid: letra}).
        self.lidos: dict = {}
        #: {gid: palavra com sugestão}, montado na primeira pergunta depois da contagem.
        self._mapa: Optional[dict] = None

    def contou(self, gids: List[int], boxes) -> None:
        """A verificação contou as palavras de novo: as letras de agora valem, e o mapa se
        refaz na próxima pergunta."""
        self.lidos = {g: b.char for g, b in zip(gids, boxes)}
        self._mapa = None

    def esquecer(self) -> None:
        """Outra página, ou as palavras mudaram fora da contagem."""
        self._mapa = None

    def _mapa_das_opinioes(self) -> dict:
        if self._mapa is None:
            gids = self.v.gids_da_contagem
            self._mapa = {}
            for d in self.v.desconhecidas:
                if d.sugestao and d.quem_sugere:
                    for i in d.indices:
                        if i < len(gids):
                            self._mapa.setdefault(gids[i], d)
        return self._mapa

    def _por_que_nao_vale(self, palavra: vf.Desconhecida) -> str:
        """Vazio se a sugestão vale para a palavra como ela está; senão, por que não."""
        gids = self.v.gids_da_palavra(palavra)
        if gids is None:
            return MUDOU
        procurados = set(gids)
        agora = {b.gid: b.entry.char for b in self.v.pagina.modelo.boxes if b.gid in procurados}
        if any(agora.get(g) != self.lidos.get(g) for g in gids):
            return MUDOU
        if any(c in camada._DE_LANCE for c in "".join(agora[g] for g in gids) + palavra.sugestao):
            return LANCE
        return ""

    def _da_palavra(self, gid: Optional[int]) -> Optional[vf.Desconhecida]:
        if self.v.lexico is None or gid is None or self.v.pagina.modelo is None:
            return None
        return self._mapa_das_opinioes().get(gid)

    def no_gid(self, gid: Optional[int]) -> Optional[vf.Desconhecida]:
        """A palavra da última contagem com a sugestão de outra leitura (do Gemma ou da camada)
        que tem o glifo `gid`, se ela ainda vale; None sem o F7, sem sugestão, na palavra que
        mudou desde a contagem ou na que tem glifo de lance."""
        palavra = self._da_palavra(gid)
        if palavra is None or self._por_que_nao_vale(palavra):
            return None
        return palavra

    def aceitar(self, gid: Optional[int]) -> None:
        """A tecla do Documento: a sugestão entra na palavra do glifo pela correção do F7 (um
        passo do desfazer; os glifos que mudaram ficam `manual`)."""
        v, p = self.v, self.v.pagina
        palavra = self._da_palavra(gid)
        if palavra is None:
            p._avisar("Nenhuma sugestão do Gemma nem da camada do PDF nesta palavra.", 6000)
            return
        motivo = self._por_que_nao_vale(palavra)
        if motivo == LANCE:
            p._avisar("A palavra tem glifo de lance: a sugestão não entra por aqui.", 6000)
            return
        if motivo:
            v.recontar()
            p._avisar("A palavra mudou desde a opinião: a sugestão velha não entra.", 6000)
            return
        v.corrigir_a_palavra(palavra, palavra.sugestao)

    def gids_desmentidos(self) -> set:
        """Os gids das palavras que o léxico aceita e o Gemma lê diferente."""
        if self.v.lexico is None:
            return set()
        gids = self.v.gids_da_contagem
        return {gids[i] for d in self.v.desconhecidas if d.motivo == gemma.MOTIVO
                for i in d.indices if i < len(gids)}
