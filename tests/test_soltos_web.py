"""=================================================================================================
 *  SPTA | tests/test_soltos_web — arrastar e soltar da interface web (caminhos reais)
 *  Formatos   → .rem, .ret, .cnab, .txt entram; outros são recusados com o motivo
 *  Tamanho    → acima de 100 MB é recusado com o tamanho e o limite na mensagem
 *  Pastas     → sem "Incluir subpastas" só a própria pasta (e avisa as subpastas); com, tudo
 *  Ponte      → lê pywebviewFullPath do evento, ignora drop fora da dropzone e devolve ao JS
 *  Obs: o arquivo "grande" é esparso (truncate): ocupa o tamanho sem gravar 100 MB no disco.
 *  ============================================================================================ """
from __future__ import annotations

import json
import sys

from spta import soltos_web
from spta.ponte_web import ao_soltar, caminhos_do_drop


def _arquivo(pasta, nome, tamanho=10):
    caminho = pasta / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "wb") as f:
        f.truncate(tamanho)
    return caminho


def test_formatos_aceitos_e_recusados(tmp_path):
    aceitos = [_arquivo(tmp_path, n) for n in ("a.rem", "B.RET", "c.cnab", "d.txt")]
    pdf = _arquivo(tmp_path, "nota.pdf")
    soltos = soltos_web.classificar([*aceitos, pdf])
    assert [a["n"] for a in soltos.aceitos] == ["a.rem", "B.RET", "c.cnab", "d.txt"]
    assert soltos.aceitos[0]["c"] == str(aceitos[0])
    assert soltos.recusados == [{"n": "nota.pdf", "motivo": soltos_web.MOTIVO_FORMATO}]
    assert "Recusado(s): nota.pdf (formato não aceito; use .rem, .ret, .cnab ou .txt)" \
        in soltos_web.mensagem(soltos)


def test_recusa_acima_de_100_mb(tmp_path):
    no_limite = _arquivo(tmp_path, "ok.ret", soltos_web.LIMITE_BYTES)
    grande = _arquivo(tmp_path, "grande.ret", soltos_web.LIMITE_BYTES + 1)
    soltos = soltos_web.classificar([no_limite, grande])
    assert [a["n"] for a in soltos.aceitos] == ["ok.ret"]
    assert soltos.recusados[0]["n"] == "grande.ret"
    assert "o limite é 100 MB por arquivo" in soltos.recusados[0]["motivo"]
    assert "grande.ret (100,0 MB; o limite é 100 MB por arquivo)" in soltos_web.mensagem(soltos)


def test_pasta_respeita_incluir_subpastas(tmp_path):
    pasta = tmp_path / "extratos"
    _arquivo(pasta, "1.ret")
    _arquivo(pasta, "leia.pdf")
    _arquivo(pasta / "jan", "2.ret")
    _arquivo(pasta / "jan" / "dia", "3.txt")

    sem = soltos_web.classificar([pasta], incluir_subpastas=False)
    assert [a["n"] for a in sem.aceitos] == ["1.ret"]
    assert sem.subpastas_ignoradas == 1 and sem.outros_formatos == 1 and not sem.recusados
    assert "1 subpasta(s) ignorada(s)" in soltos_web.mensagem(sem)

    com = soltos_web.classificar([pasta], incluir_subpastas=True)
    assert sorted(a["n"] for a in com.aceitos) == ["1.ret", "2.ret", "3.txt"]
    assert com.subpastas_ignoradas == 0


def test_repetidos_e_inexistentes(tmp_path):
    arquivo = _arquivo(tmp_path, "a.ret")
    # No Windows o caminho ignora maiúsculas; no Linux, não (os.path.normcase).
    repetido = str(arquivo).upper() if sys.platform == "win32" else str(arquivo)
    soltos = soltos_web.classificar([arquivo, tmp_path / "sumiu.ret"],
                                    ja_na_lista=[repetido])
    assert soltos.aceitos == []
    assert {r["motivo"] for r in soltos.recusados} == {soltos_web.MOTIVO_REPETIDO,
                                                       soltos_web.MOTIVO_INEXISTENTE}


class _JanelaFalsa:
    def __init__(self, estado):
        self.estado, self.enviado = estado, None

    def evaluate_js(self, codigo):
        if "sptaEstadoDrop" in codigo:
            return self.estado
        self.enviado = json.loads(codigo[codigo.index("(") + 1:codigo.rindex(")")])
        return None


def _evento(*caminhos):
    return {"type": "drop", "dataTransfer": {"files": [
        {"name": c.name, "pywebviewFullPath": str(c)} for c in caminhos]}}


def test_ponte_le_caminho_completo_e_devolve_ao_js(tmp_path):
    a, b = _arquivo(tmp_path, "a.ret"), _arquivo(tmp_path, "b.doc")
    assert caminhos_do_drop(_evento(a, b)) == [str(a), str(b)]
    janela = _JanelaFalsa({"naZona": True, "sub": False, "caminhos": []})
    ao_soltar(janela, _evento(a, b))
    assert [x["c"] for x in janela.enviado["aceitos"]] == [str(a)]
    assert janela.enviado["recusados"][0]["n"] == "b.doc"


def test_ponte_ignora_drop_fora_da_dropzone(tmp_path):
    janela = _JanelaFalsa({"naZona": False})
    ao_soltar(janela, _evento(_arquivo(tmp_path, "a.ret")))
    assert janela.enviado is None


def test_ponte_sem_caminho_avisa(tmp_path):
    janela = _JanelaFalsa({"naZona": True})
    ao_soltar(janela, {"type": "drop", "dataTransfer": {"files": [{"name": "a.ret"}]}})
    assert janela.enviado["aceitos"] == []
    assert "Não foi possível obter o caminho" in janela.enviado["mensagem"]
