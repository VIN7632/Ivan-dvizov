"""Игра «Пинг-понг» для двух игроков на tkinter.

Левая ракетка управляется клавишами W/S, правая - стрелками вверх/вниз.
Пробел ставит игру на паузу, клавиша R (или кнопка RESTART) начинает
игру заново.
"""
import random
import tkinter as tk


class Game:
    """Игра «Пинг-понг»: окно, ракетки, мяч, физика и отрисовка.

    Класс создаёт все виджеты в переданном корневом окне, обрабатывает
    нажатия клавиш и сам запускает игровой цикл (около 60 кадров в секунду).
    """

    W, H = 600, 400                       # размер игрового поля, пикселей
    PAD_W, PAD_H, PAD_SPEED = 10, 80, 6   # ширина, высота и скорость ракетки
    BALL_R = 18                           # радиус мяча
    SPEEDUP = 1.1                         # ускорение мяча после удара
    FRAME_DELAY_MS = 16                   # пауза между кадрами, мс

    def __init__(self, root):
        """Создать интерфейс, привязать клавиши и запустить игровой цикл.

        :param root: корневое окно tkinter.Tk.
        """
        self.root = root
        root.title("Пинг-понг")
        root.configure(bg="white")
        root.resizable(False, False)

        panel = tk.Frame(root, width=180, bg="white", padx=10, pady=10)
        panel.pack(side=tk.LEFT, fill=tk.Y)
        panel.pack_propagate(False)
        tk.Button(panel, text="RESTART", width=12, takefocus=False,
                  command=self.reset).pack(anchor="nw")
        self.key_label = tk.Label(panel, text="Key: None", bg="white",
                                  font=("Times New Roman", 13), anchor="w")
        self.key_label.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas = tk.Canvas(root, width=self.W, height=self.H,
                                bg="black", highlightthickness=0)
        self.canvas.pack(side=tk.RIGHT, padx=10, pady=10)

        root.bind("<KeyPress>", self.on_press)
        root.bind("<KeyRelease>", self.on_release)
        self.reset()
        self.loop()

    def reset(self):
        """Начать игру заново: обнулить счёт, ракетки и запустить мяч."""
        self.score = [0, 0]
        self.pad_y = [self.H / 2, self.H / 2]   # центры ракеток по вертикали
        self.pad_v = [0, 0]                     # скорости ракеток
        self.ball_x, self.ball_y = self.W / 2, self.H / 2
        self.spawn_ball(random.choice([-1, 1]))
        self.paused = False

    def spawn_ball(self, direction):
        """Поставить мяч в центр поля и задать ему случайную скорость.

        :param direction: -1 - мяч летит влево, 1 - вправо.
        """
        self.ball_x, self.ball_y = self.W / 2, self.H / 2
        self.bvx = direction * random.uniform(3.5, 5.0)
        self.bvy = random.choice([-1, 1]) * random.uniform(1.5, 3.5)

    def on_press(self, event):
        """Обработать нажатие клавиши (движение ракеток, пауза, сброс).

        Буквы W, S и R работают и в русской раскладке (Ц, Ы, К).
        """
        key = event.keysym.lower()
        if key in ("w", "cyrillic_tse"):
            self.pad_v[0] = -self.PAD_SPEED
        elif key in ("s", "cyrillic_yeru"):
            self.pad_v[0] = self.PAD_SPEED
        elif key == "up":
            self.pad_v[1] = -self.PAD_SPEED
        elif key == "down":
            self.pad_v[1] = self.PAD_SPEED
        elif key == "space":
            self.paused = not self.paused
        elif key in ("r", "cyrillic_ka"):
            self.reset()
        self.key_label.config(text=f"Key: {event.keysym}")

    def on_release(self, event):
        """Остановить ракетку, когда игрок отпустил клавишу движения."""
        key = event.keysym.lower()
        if key in ("w", "s", "cyrillic_tse", "cyrillic_yeru"):
            self.pad_v[0] = 0
        elif key in ("up", "down"):
            self.pad_v[1] = 0

    def step(self):
        """Выполнить один шаг физики: движение ракеток и мяча, удары."""
        if self.paused:
            return

        # Сдвигаем ракетки и не даём им выйти за границы поля:
        # центр ракетки должен оставаться в [PAD_H / 2, H - PAD_H / 2].
        for i in range(2):
            self.pad_y[i] += self.pad_v[i]
            self.pad_y[i] = max(self.PAD_H / 2,
                                min(self.H - self.PAD_H / 2, self.pad_y[i]))

        # Равномерное движение мяча: координата += скорость за кадр.
        self.ball_x += self.bvx
        self.ball_y += self.bvy

        # Отражение от верхней и нижней стенок: меняем знак вертикальной
        # скорости и возвращаем мяч внутрь поля, чтобы он не "залип".
        hit_wall = (self.ball_y - self.BALL_R <= 0
                    or self.ball_y + self.BALL_R >= self.H)
        if hit_wall:
            self.bvy = -self.bvy
            self.ball_y = max(self.BALL_R,
                              min(self.H - self.BALL_R, self.ball_y))

        # Мяч достиг левой или правой линии. Ракетка отбивает мяч, если
        # расстояние по вертикали от мяча до центра ракетки не больше
        # половины высоты ракетки плюс радиус мяча.
        reach = self.PAD_H / 2 + self.BALL_R
        if self.ball_x - self.BALL_R <= self.PAD_W:
            if abs(self.ball_y - self.pad_y[0]) <= reach:
                self.ball_x = self.PAD_W + self.BALL_R
                self._bounce_from_paddle()
            else:
                self.score[1] += 1
                self.spawn_ball(1)
        elif self.ball_x + self.BALL_R >= self.W - self.PAD_W:
            if abs(self.ball_y - self.pad_y[1]) <= reach:
                self.ball_x = self.W - self.PAD_W - self.BALL_R
                self._bounce_from_paddle()
            else:
                self.score[0] += 1
                self.spawn_ball(-1)

    def _bounce_from_paddle(self):
        """Отразить мяч от ракетки и ускорить его на SPEEDUP."""
        self.bvx = -self.bvx * self.SPEEDUP
        self.bvy = self.bvy * self.SPEEDUP

    def draw(self):
        """Перерисовать поле: линии, счёт, ракетки и мяч."""
        canvas = self.canvas
        canvas.delete("all")
        canvas.create_line(self.W / 2, 0, self.W / 2, self.H, fill="white")
        canvas.create_line(self.PAD_W, 0, self.PAD_W, self.H, fill="white")
        canvas.create_line(self.W - self.PAD_W, 0,
                           self.W - self.PAD_W, self.H, fill="white")

        font = ("Times New Roman", 44)
        canvas.create_text(self.W * 0.35, 100, text=str(self.score[0]),
                           fill="#f2c4ce", font=font)
        canvas.create_text(self.W * 0.65, 100, text=str(self.score[1]),
                           fill="#f2c4ce", font=font)

        for i in range(2):
            x = self.PAD_W / 2 if i == 0 else self.W - self.PAD_W / 2
            canvas.create_rectangle(
                x - self.PAD_W / 2, self.pad_y[i] - self.PAD_H / 2,
                x + self.PAD_W / 2, self.pad_y[i] + self.PAD_H / 2,
                fill="white", outline="white")

        canvas.create_oval(
            self.ball_x - self.BALL_R, self.ball_y - self.BALL_R,
            self.ball_x + self.BALL_R, self.ball_y + self.BALL_R,
            fill="white", outline="#ccc", width=2)

    def loop(self):
        """Выполнить шаг и отрисовку, затем запланировать следующий кадр."""
        self.step()
        self.draw()
        self.root.after(self.FRAME_DELAY_MS, self.loop)


def main():
    """Создать окно и запустить главный цикл игры «Пинг-понг»."""
    root = tk.Tk()
    Game(root)
    root.mainloop()


if __name__ == "__main__":
    main()
