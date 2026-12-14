<p align="center">
  <img src="src/spta/interface/assets/icone/spta.png" alt="Logo do SPTA" width="128" height="128">
</p>

# SPTA | Sistema de Padronização e Transformação de Arquivos

Aplicativo desktop para Windows (Python + Tkinter, sem dependências externas) que **organiza
extratos bancários** recebidos em arquivos `.RET` numa estrutura de pastas única, previsível e
auditável. Também renomeia PDFs de medição no padrão da empresa.

Os bancos entregam extratos com nomes e formatos diferentes, e o nome traz a data de **geração**,
não a do movimento. O SPTA lê cada extrato, descobre **de qual conta** ele é pelo *conteúdo* e o
guarda sempre no mesmo lugar, na pasta do **dia anterior** à modificação do arquivo (regra D-1):

```
<pasta>/MM.AAAA/DD.MM/<conta>.txt          ex.: modificado em 04/12/2026 → 12.2026/03.12/7001.txt
```

## Garantias

- **Só `.RET` são lidos**; o conteúdo **nunca é alterado** (só renomeado e movido/copiado).
- **Simula antes de executar**: a análise é somente leitura e mostra o que vai acontecer.
- **Nada é sobrescrito**: conta repetida recebe `(1)`, `(2)`...; conta sem movimento, `.1`, `.2`...
- **Cópias conferidas por SHA-256**: arquivo com várias contas gera uma cópia por conta, e o
  original só é apagado depois que todas conferem.
- **Reconfere antes de executar**: se algo mudou desde a prévia, o item é **BLOQUEADO**.
- **Na dúvida, não mexe**: arquivo não reconhecido fica onde está.
- **Tudo rastreado e reversível**: histórico local, log CSV e eventos; cada execução pode ser
  **desfeita** com conferência de hash.
- **Nunca processa sozinho**: o monitoramento só detecta; só a tarefa agendada, configurada de
  propósito, executa.

```
seleção ─► análise (prévia) ─► validação ─► confirmação ─► processamento ─► histórico / log
                                                                   └─► desfazer (opcional)
```

## Bancos

| Banco           | CLI        | COMPE | Layouts                                    |
|-----------------|------------|-------|--------------------------------------------|
| Banco do Brasil | `bb`       | 001   | CNAB200, CNAB240, TEXTO (internet banking) |
| Itaú Unibanco   | `itau`     | 341   | ainda não cadastrado                       |
| Bradesco        | `bradesco` | 237   | ainda não cadastrado                       |
| Caixa           | `caixa`    | 104   | ainda não cadastrado                       |

## Uso rápido

1. Abra o `SPTA.exe` (dentro da pasta `SPTA`) e escolha o **banco**.
2. Selecione uma **pasta** ou **arquivo(s)** e confira a prévia: nada é alterado nessa etapa.
3. Clique em **Processar**, confirme e veja o resultado na lista e no Histórico.

Pela linha de comando (sem `--executar`, só simula):

```
SPTA.exe --cli "D:\Extratos" [--banco bb] [--subpastas] [--executar] [--json] | Out-String
```

## Documentação

- **[Guia de uso](docs/USO.md)**: páginas da interface, linha de comando, execução agendada,
  extratos faltando, resumo por e-mail/Teams, saldos e lançamentos, arquivamento e dados locais.
- **[Desenvolvimento](docs/DESENVOLVIMENTO.md)**: ambiente, segredos e dados reais, estrutura do
  código, novo banco, build do `.exe` e versão/tag.
- **[Segurança](.github/SECURITY.md)**: varredura, correções, riscos aceitos e como relatar uma
  vulnerabilidade.

## Licença

[MIT](LICENSE.md). As fontes embutidas seguem a SIL Open Font License (veja o LICENSE.md).
