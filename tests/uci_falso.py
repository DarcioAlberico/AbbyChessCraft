"""Um programa UCI de mentira, para `Motor` falar com um processo de verdade: `python uci_falso.py modo`.
O modo é o placar que ele dá ("cp 34", "mate -2"), ou "cai", que sai na primeira pergunta."""

import sys


def main(modo: str) -> None:
    for linha in sys.stdin:
        comando = linha.split()[0] if linha.split() else ""
        if comando == "uci":
            print("id name Falso 1\noption name Threads type spin default 1 min 1 max 4\n"
                  "option name Hash type spin default 16 min 1 max 64\nuciok", flush=True)
        elif comando == "isready":
            print("readyok", flush=True)
        elif comando == "go" and modo == "cai":
            return
        elif comando == "go":
            print(f"info depth 1 score {modo} nodes 1\nbestmove (none)", flush=True)
        elif comando == "quit":
            return


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]))
