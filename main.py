"""Точка входа проекта: запуск одной из игр.

Без аргументов открывается меню выбора игры. Если передать аргумент
``pingpong`` или ``asteroids``, нужная игра запускается сразу.
"""
import sys
import tkinter as tk
from typing import Callable, Dict, List, Optional

import ping_pong


def run_ping_pong() -> None:
    """Запустить игру «Пинг-понг»."""
    ping_pong.main()


def run_asteroids() -> None:
    """Запустить игру «Астероиды»."""
    # Импорт здесь, чтобы Pillow требовался только для «Астероидов».
    import asteroids
    asteroids.main()


GAMES: Dict[str, Callable[[], None]] = {
    "pingpong": run_ping_pong,
    "asteroids": run_asteroids,
}


def choose_game() -> Optional[str]:
    """Показать меню и вернуть ключ выбранной игры (None - окно закрыто)."""
    choice: List[str] = []
    root = tk.Tk()
    root.title("Tkinter Games")
    root.resizable(False, False)

    def pick(key: str) -> None:
        """Запомнить выбор и закрыть меню."""
        choice.append(key)
        root.destroy()

    tk.Label(root, text="Выберите игру", font=("Times New Roman", 16),
             padx=40, pady=12).pack()
    tk.Button(root, text="Пинг-понг", width=22,
              command=lambda: pick("pingpong")).pack(padx=20, pady=4)
    tk.Button(root, text="Астероиды", width=22,
              command=lambda: pick("asteroids")).pack(padx=20, pady=(4, 20))
    root.mainloop()
    return choice[0] if choice else None


def main(argv: Optional[List[str]] = None) -> int:
    """Запустить выбранную игру и вернуть код завершения программы."""
    args = sys.argv[1:] if argv is None else argv
    key = args[0].lower() if args else choose_game()
    if key is None:
        return 0
    game = GAMES.get(key)
    if game is None:
        print(f"Неизвестная игра: {key}. Доступно: {', '.join(GAMES)}")
        return 2
    game()
    return 0


if __name__ == "__main__":
    sys.exit(main())
