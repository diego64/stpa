"""=================================================================================================
 *  SPTA | iniciar_spta — ponto de entrada usado pelo PyInstaller
 *  Gerar o executável → python -m PyInstaller --clean --noconfirm SPTA.spec
 *  Resultado          → dist/SPTA.exe (janela; com --cli funciona como linha de comando)
 *  Obs: só chama spta.app.main(); toda a lógica fica no pacote src/spta.
 *  ============================================================================================ """
import sys

from spta.app import main

if __name__ == "__main__":
    sys.exit(main())
