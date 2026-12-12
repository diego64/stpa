"""=================================================================================================
 *  SPTA | componentes/partes_nome — o nome do PDF em partes coloridas (padrão e prévia)
 *  Cores      → cada campo tem a sua (tema.PARTE_*): Empresa, Contrato, Medição e NF. As mesmas
 *               no bloco do padrão (cabeçalho) e na prévia do novo nome (painel)
 *  PadraoNome → "Padrão do nome:" + chips EMPRESA - CONTRATO - nº - MEDICAO - nº - NF nº .pdf
 *  PreviaNome → bloco destacado com o nome montado a cada tecla; campo vazio aparece como
 *               [medição] apagado. Embaixo: caracteres do nome, tamanho do caminho completo e
 *               aviso perto do limite do Windows; motivo do bloqueio; botão "Copiar nome"
 *  Obs: a cor nunca é o único sinal: os vazios têm colchetes e os avisos têm ícone e texto.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from pathlib import Path

from spta import renomeacao
from spta.interface import icones, tema
from spta.interface.componentes.aviso_flutuante import mostrar_aviso
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.dica import associar_dica
from spta.interface.tema import px

CORES_PARTE = {"empresa": ("PARTE_EMPRESA", "PARTE_EMPRESA_FUNDO"),
               "contrato": ("PARTE_CONTRATO", "PARTE_CONTRATO_FUNDO"),
               "medicao": ("PARTE_MEDICAO", "PARTE_MEDICAO_FUNDO"),
               "nota_fiscal": ("PARTE_NF", "PARTE_NF_FUNDO")}
ROTULO_CHIP = {"empresa": "EMPRESA", "contrato": "nº contrato", "medicao": "nº medição",
               "nota_fiscal": "nº NF"}
LIMITE = renomeacao.LIMITE_CAMINHO_WINDOWS
PERTO_DO_LIMITE = LIMITE - 25


def cores_da_parte(campo: str) -> tuple[str, str]:
    """(texto, fundo) da parte, lidos do tema atual."""
    texto, fundo = CORES_PARTE[campo]
    return getattr(tema, texto), getattr(tema, fundo)


class PadraoNome(tk.Frame):
    def __init__(self, master: tk.Misc, fundo: str | None = None) -> None:
        fundo = fundo or tema.FUNDO
        super().__init__(master, bg=fundo)
        tk.Label(self, text="Padrão do nome:", bg=fundo, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno")).pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        for campo, texto, _preenchido in renomeacao.partes_do_nome(renomeacao.DadosPdf()):
            if campo:
                cor, cor_fundo = cores_da_parte(campo)
                chip = tk.Label(self, text=ROTULO_CHIP[campo], bg=cor_fundo, fg=cor,
                                font=tema.fonte("pequeno_negrito"), padx=px(6), pady=px(1))
                associar_dica(chip, renomeacao.ROTULOS_CAMPOS[campo])
            else:
                chip = tk.Label(self, text=texto.strip() or texto, bg=fundo, fg=tema.TEXTO,
                                font=tema.fonte("pequeno"), padx=px(3))
            chip.pack(side="left")


class PreviaNome(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.BRANCO)
        self.columnconfigure(0, weight=1)
        topo = tk.Frame(self, bg=tema.BRANCO)
        topo.grid(row=0, column=0, sticky="ew")
        tk.Label(topo, text="Novo nome", bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("texto_negrito")).pack(side="left")
        self._copiar = Botao(topo, "Copiar nome", self.copiar, icone="copiar", variante="texto",
                             fundo_externo=tema.BRANCO, altura=24)
        self._copiar.pack(side="right")
        self._texto = tk.Text(self, height=2, wrap="char", relief="flat", bd=0,
                              bg=tema.CINZA_CLARO, fg=tema.TEXTO, font=tema.fonte("mono"),
                              padx=px(8), pady=px(6), highlightthickness=1,
                              highlightbackground=tema.BORDA, cursor="arrow",
                              takefocus=0)
        self._texto.grid(row=1, column=0, sticky="ew", pady=(px(tema.ESPACO_XS), 0))
        for campo in CORES_PARTE:
            cor, fundo = cores_da_parte(campo)
            self._texto.tag_configure(campo, foreground=cor, background=fundo)
        self._texto.tag_configure("vazio", foreground=tema.TEXTO_PLACEHOLDER)
        self._texto.tag_configure("fixo", foreground=tema.TEXTO)
        self._info = tk.Label(self, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                              font=tema.fonte("pequeno"), anchor="w", justify="left")
        self._info.grid(row=2, column=0, sticky="ew", pady=(px(tema.ESPACO_XS), 0))
        linha_alerta = tk.Frame(self, bg=tema.BRANCO)
        linha_alerta.grid(row=3, column=0, sticky="ew")
        linha_alerta.columnconfigure(1, weight=1)
        self._alerta_icone = tk.Label(linha_alerta, text="", bg=tema.BRANCO,
                                      font=icones.fonte_icone(9))
        self._alerta_icone.grid(row=0, column=0, sticky="nw", pady=(px(2), 0))
        self._alerta = tk.Label(linha_alerta, text="", bg=tema.BRANCO, fg=tema.VERMELHO,
                                font=tema.fonte("pequeno"), anchor="w", justify="left")
        self._alerta.grid(row=0, column=1, sticky="ew")
        for rotulo in (self._info, self._alerta):
            rotulo.bind("<Configure>", lambda e, r=rotulo: r.configure(
                wraplength=max(px(120), e.width)))
        self._nome = ""
        self.limpar()

    # --- API -------------------------------------------------------------- #
    def limpar(self) -> None:
        self._escrever([("", "—", True)])
        self._nome = ""
        self._copiar.habilitar(False)
        self._info.configure(text="Selecione um PDF para ver o novo nome.")
        self._mostrar_alerta("", "")

    def mostrar(self, dados: renomeacao.DadosPdf, pasta: Path | None, situacao: str,
                motivo: str) -> None:
        partes = renomeacao.partes_do_nome(dados)
        self._escrever(partes)
        completo = all(preenchido for _c, _t, preenchido in partes)
        nome = "".join(t for _c, t, _p in partes)
        self._nome = nome if completo else ""
        self._copiar.habilitar(completo)
        caminho = len(str(pasta / nome)) if pasta is not None else len(nome)
        faltam = [renomeacao.ROTULOS_CAMPOS[c].lower() for c, _t, p in partes if c and not p]
        info = f"{len(nome)} caracteres · caminho completo: {caminho} de {LIMITE}"
        if faltam:
            info = f"Falta: {', '.join(faltam)} · " + info
        self._info.configure(text=info)
        if situacao == renomeacao.BLOQUEADO and motivo:
            self._mostrar_alerta("erro", f"Bloqueado: {motivo}")
        elif situacao == renomeacao.ERRO and motivo:
            self._mostrar_alerta("erro", f"Erro: {motivo}")
        elif situacao == renomeacao.IGNORADO:
            self._mostrar_alerta("info", "O arquivo já tem este nome: nada a renomear.")
        elif caminho > PERTO_DO_LIMITE:
            self._mostrar_alerta("aviso", f"Perto do limite de {LIMITE} caracteres do Windows "
                                          f"para o caminho completo.")
        else:
            self._mostrar_alerta("", "")

    def mostrar_renomeado(self, nome: str, anterior: str) -> None:
        self._escrever([("", nome, True)])
        self._nome = nome
        self._copiar.habilitar(True)
        self._info.configure(text=f"Renomeado. Nome anterior: {anterior}")
        self._mostrar_alerta("sucesso", "Renomeado nesta sessão (pode ser desfeito).")

    def copiar(self) -> None:
        if not self._nome:
            return
        self.clipboard_clear()
        self.clipboard_append(self._nome)
        mostrar_aviso(self, "Nome copiado para a área de transferência.", "sucesso")

    @property
    def nome(self) -> str:
        return self._nome

    # --- interno ----------------------------------------------------------- #
    def _escrever(self, partes: list[tuple[str, str, bool]]) -> None:
        texto = self._texto
        texto.configure(state="normal")
        texto.delete("1.0", "end")
        for campo, trecho, preenchido in partes:
            tag = (campo if preenchido else "vazio") if campo else "fixo"
            texto.insert("end", trecho, tag)
        texto.configure(state="disabled")

    def _mostrar_alerta(self, tipo: str, mensagem: str) -> None:
        cores = {"erro": tema.VERMELHO, "aviso": tema.LARANJA, "info": tema.TEXTO_SECUNDARIO,
                 "sucesso": tema.VERDE}
        nome_icone = {"erro": "erro", "aviso": "aviso", "info": "info", "sucesso": "sucesso"}
        if not mensagem:
            self._alerta.configure(text="")
            self._alerta_icone.configure(text="")
            return
        self._alerta.configure(text=mensagem, fg=cores[tipo])
        self._alerta_icone.configure(text=icones.glifo(nome_icone[tipo]), fg=cores[tipo])
        self._alerta_icone.grid_configure(padx=(0, px(6)) if icones.disponivel() else 0)
