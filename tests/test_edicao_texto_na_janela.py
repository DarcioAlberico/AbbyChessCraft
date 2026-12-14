from abbychess.app.edicao_texto_na_janela import EdicaoTextoNaJanela

def test_correcao_na_origem_delega_navegacao(monkeypatch):
    class Barra:
        def showMessage(self, *_): pass
    class Pagina:
        def ir_para(self, pid):
            self.pid = pid
            return True
    alvo = EdicaoTextoNaJanela()
    alvo.pagina = Pagina()
    alvo.statusBar = lambda: Barra()
    alvo._corrigir_na_origem_editorial(3, {"pid": 3})
    assert alvo.pagina.pid == 3
