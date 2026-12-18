"""Точка входа: python main.py [путь_к_файлу_хранилища]"""
import os
import sys

from gui import App
from storage import Vault


def main():
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault.db")
    App(Vault(path)).mainloop()


if __name__ == "__main__":
    main()
