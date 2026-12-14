# -*- mode: python ; coding: utf-8 -*-
"""=================================================================================================
 *  SPTA | SPTA.spec — configuração do PyInstaller
 *  Gerar o executável → python -m PyInstaller --clean --noconfirm SPTA.spec
 *  Resultado          → pasta dist/SPTA/ (SPTA.exe + _internal), sem console
 *  Formato pasta      → abre em ~1 s; o arquivo único extraía ~15 MB para %TEMP% a cada
 *                       abertura (com o antivírus examinando, ~30 s). Copie a pasta inteira.
 *  Obs: inclui as fontes de src/spta/interface/assets/fontes (licença SIL OFL) e o
 *       agendamento/registrar_tarefa.ps1 (usado pela página Agendamento).
 *  Ícone              → src/spta/interface/assets/icone/spta.ico (gerado de
 *                       image/icone_palheta_fundo_escuro.png, cantos arredondados);
 *                       o mesmo arquivo vai embutido para a janela usar em tempo de execução
 *  ============================================================================================ """

a = Analysis(
    ['iniciar_spta.py'],
    pathex=['src'],
    binaries=[],
    # fontes (Space Grotesk, Inter, JetBrains Mono - SIL OFL) usadas pela interface
    datas=[('src/spta/interface/assets/fontes', 'spta/interface/assets/fontes'),
           ('src/spta/interface/assets/icone', 'spta/interface/assets/icone'),
           ('src/spta/interface/assets/bancos', 'spta/interface/assets/bancos'),
           # página Agendamento: registra a tarefa pelo mesmo script do build.bat
           ('agendamento/registrar_tarefa.ps1', 'agendamento')],
    hiddenimports=['spta.interface.cli', 'spta.interface.gui'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # formato pasta: bibliotecas ficam em _internal (COLLECT)
    name='SPTA',
    icon='src/spta/interface/assets/icone/spta.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='SPTA',
)
