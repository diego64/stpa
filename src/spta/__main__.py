"""=================================================================================================
 *  SPTA | __main__ — permite executar com ``python -m spta``
 *  python -m spta                    → abre a janela
 *  python -m spta --cli <caminho>... → linha de comando (veja interface/cli.py)
 *  ============================================================================================ """
import sys

from spta.app import main

sys.exit(main())
