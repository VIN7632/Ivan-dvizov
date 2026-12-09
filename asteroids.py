"""Игра «Астероиды» на tkinter.

Модуль состоит из четырёх частей:

* модель игры (``Ship``, ``Sprite``, ``GameModel``) - вся логика и
  векторная математика, без привязки к tkinter;
* генерация спрайтов на Pillow (корабль, астероиды, ракеты, взрывы, фон);
* отрисовка (``Assets``, ``Renderer``) на ``tkinter.Canvas``;
* окно приложения (``AsteroidsApp``): панель, клавиши и главный цикл.

Управление: стрелки влево/вправо - поворот, вверх - тяга, пробел - огонь.
"""
import math
import os
import random
import tkinter as tk
from typing import Callable, Dict, List, Set, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageTk

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")

CANVAS_WIDTH = 800
CANVAS_HEIGHT = 600
PANEL_WIDTH = 190
WINDOW_TITLE = "Asteroids"
FRAME_DELAY_MS = 16

INITIAL_LIVES = 3
INITIAL_SCORE = 0
DEBRIS_SPEED = 1.2

SPLASH_CENTER_X = CANVAS_WIDTH / 2
SPLASH_CENTER_Y = CANVAS_HEIGHT / 2
SPLASH_WIDTH = 400
SPLASH_HEIGHT = 300

SHIP_RADIUS = 35
SHIP_ANGULAR_VEL = 0.08
SHIP_THRUST_ACCEL = 0.22
SHIP_FRICTION = 0.018
SHIP_TILE_SIZE = (90, 90)

MISSILE_RADIUS = 4
MISSILE_SPEED = 11.0
MISSILE_LIFESPAN = 42
MISSILE_TILE_SIZE = (16, 16)

ROCK_RADIUS = 40
ROCK_MAX_COUNT = 12
ROCK_SPAWN_INTERVAL_MS = 1000
ROCK_MIN_SPEED = 1.0
ROCK_MAX_SPEED = 3.2
ROCK_MAX_ANGULAR_VEL = 0.06
ROCK_SAFE_DIST = 110.0
ROCK_TILE_SIZE = (90, 90)
ROCK_VARIANTS = 3                # сколько разных картинок астероидов

EXPLOSION_TILES = 16
EXPLOSION_TILE_SIZE = (100, 100)
EXPLOSION_RADIUS = 45
EXPLOSION_FRAMES_PER_TILE = 2    # сколько кадров игры показывается один тайл

SUPERSAMPLE = 4                  # рисуем в 4 раза крупнее для сглаживания
ROTATION_STEPS = 72              # шаг поворота спрайтов: 360 / 72 = 5 град.


def angle_to_vector(ang: float) -> Tuple[float, float]:
    """Вернуть единичный вектор направления для угла в радианах."""
    return math.cos(ang), math.sin(ang)


def dist(p: Tuple[float, float], q: Tuple[float, float]) -> float:
    """Вернуть евклидово расстояние между точками p и q."""
    return math.hypot(p[0] - q[0], p[1] - q[1])


class ImageInfo:
    """Описание изображения спрайта: центр, размер, радиус и время жизни."""

    def __init__(
        self,
        center: Tuple[float, float],
        size: Tuple[int, int],
        radius: float = 0.0,
        lifespan: float = float("inf"),
        animated: bool = False,
    ) -> None:
        """Сохранить параметры изображения.

        :param center: центр изображения внутри тайла, пиксели.
        :param size: размер одного тайла (ширина, высота).
        :param radius: радиус столкновений.
        :param lifespan: время жизни в кадрах (inf - бесконечно).
        :param animated: True, если спрайт состоит из кадров анимации.
        """
        self.center = center
        self.size = size
        self.radius = radius
        self.lifespan = lifespan
        self.animated = animated


class Ship:
    """Корабль игрока: положение, скорость, поворот и тяга."""

    def __init__(
        self, pos: Tuple[float, float], vel: Tuple[float, float], angle: float
    ) -> None:
        """Создать корабль в точке pos со скоростью vel и углом angle."""
        self.x = float(pos[0])
        self.y = float(pos[1])
        self.vx = float(vel[0])
        self.vy = float(vel[1])
        self.angle = float(angle)
        self.angle_vel = 0.0
        self.thrust = False
        self.radius = SHIP_RADIUS

    def set_thrust(self, on: bool) -> None:
        """Включить или выключить двигатель."""
        self.thrust = on

    def increment_angle_vel(self) -> None:
        """Увеличить угловую скорость (поворот по часовой стрелке)."""
        self.angle_vel += SHIP_ANGULAR_VEL

    def decrement_angle_vel(self) -> None:
        """Уменьшить угловую скорость (поворот против часовой стрелки)."""
        self.angle_vel -= SHIP_ANGULAR_VEL

    def respawn(self) -> None:
        """Вернуть корабль в центр поля и обнулить скорость и поворот."""
        self.x = CANVAS_WIDTH / 2
        self.y = CANVAS_HEIGHT / 2
        self.vx = 0.0
        self.vy = 0.0
        self.angle = 0.0
        self.angle_vel = 0.0
        self.thrust = False

    def shoot(self) -> "Sprite":
        """Создать ракету, вылетающую из носа корабля, и вернуть её."""
        forward_x, forward_y = angle_to_vector(self.angle)
        # Ракета появляется на носу: центр корабля + радиус * направление.
        missile_x = self.x + self.radius * forward_x
        missile_y = self.y + self.radius * forward_y
        # Скорости складываются: ракета наследует скорость корабля
        # и получает свою собственную вдоль направления носа.
        missile_vx = self.vx + forward_x * MISSILE_SPEED
        missile_vy = self.vy + forward_y * MISSILE_SPEED
        info = ImageInfo(
            center=(8, 8),
            size=MISSILE_TILE_SIZE,
            radius=MISSILE_RADIUS,
            lifespan=MISSILE_LIFESPAN,
        )
        return Sprite(
            pos=(missile_x, missile_y),
            vel=(missile_vx, missile_vy),
            angle=self.angle,
            angle_vel=0.0,
            kind="missile",
            image_info=info,
        )

    def update(self) -> None:
        """Сдвинуть корабль на один кадр: поворот, тяга, трение, позиция."""
        self.angle += self.angle_vel
        # Поле замкнуто в тор: вылетев за край, корабль появляется
        # с противоположной стороны (остаток от деления на размер поля).
        self.x = (self.x + self.vx) % CANVAS_WIDTH
        self.y = (self.y + self.vy) % CANVAS_HEIGHT
        if self.thrust:
            # Тяга даёт ускорение вдоль носа: a = k * (cos(a), sin(a)).
            forward_x, forward_y = angle_to_vector(self.angle)
            self.vx += forward_x * SHIP_THRUST_ACCEL
            self.vy += forward_y * SHIP_THRUST_ACCEL
        # Трение уменьшает скорость на долю за кадр: v <- v * (1 - k).
        self.vx *= 1.0 - SHIP_FRICTION
        self.vy *= 1.0 - SHIP_FRICTION
        # Очень маленькую скорость обнуляем, чтобы корабль не "дрейфовал".
        if math.hypot(self.vx, self.vy) < 0.01:
            self.vx = 0.0
            self.vy = 0.0


class Sprite:
    """Движущийся объект игры: астероид, ракета или взрыв."""

    def __init__(
        self,
        pos: Tuple[float, float],
        vel: Tuple[float, float],
        angle: float,
        angle_vel: float,
        kind: str,
        image_info: ImageInfo,
        variant: int = 0,
    ) -> None:
        """Создать спрайт.

        :param pos: начальное положение (x, y).
        :param vel: скорость (vx, vy) в пикселях за кадр.
        :param angle: начальный угол поворота, радианы.
        :param angle_vel: угловая скорость, радианы за кадр.
        :param kind: тип спрайта: "rock", "missile" или "explosion".
        :param image_info: параметры изображения.
        :param variant: номер картинки (для разных видов астероидов).
        """
        self.x = float(pos[0])
        self.y = float(pos[1])
        self.vx = float(vel[0])
        self.vy = float(vel[1])
        self.angle = float(angle)
        self.angle_vel = float(angle_vel)
        self.kind = kind
        self.radius = image_info.radius
        self.lifespan = image_info.lifespan
        self.animated = image_info.animated
        self.variant = variant
        self.age = 0

    def update(self) -> bool:
        """Сдвинуть спрайт на один кадр; вернуть True, если время вышло."""
        self.angle += self.angle_vel
        self.x = (self.x + self.vx) % CANVAS_WIDTH
        self.y = (self.y + self.vy) % CANVAS_HEIGHT
        self.age += 1
        return self.age >= self.lifespan

    def collide(self, other: object) -> bool:
        """Проверить столкновение с объектом, у которого есть x, y, radius.

        Объекты считаются кругами и сталкиваются, если расстояние между
        центрами не больше суммы радиусов.
        """
        other_x = getattr(other, "x", 0.0)
        other_y = getattr(other, "y", 0.0)
        other_r = getattr(other, "radius", 0.0)
        distance = dist((self.x, self.y), (other_x, other_y))
        return distance <= (self.radius + other_r)


class GameModel:
    """Состояние и правила игры: корабль, группы спрайтов, жизни, счёт."""

    def __init__(self) -> None:
        """Создать модель в состоянии заставки (игра ещё не начата)."""
        self.lives = INITIAL_LIVES
        self.score = INITIAL_SCORE
        self.started = False
        self.debris_time = 0.0
        self.ship = Ship(
            pos=(CANVAS_WIDTH / 2, CANVAS_HEIGHT / 2),
            vel=(0.0, 0.0),
            angle=0.0,
        )
        self.rock_group: Set[Sprite] = set()
        self.missile_group: Set[Sprite] = set()
        self.explosion_group: Set[Sprite] = set()

    def is_splash_clicked(self, x: float, y: float) -> bool:
        """Проверить, попал ли клик (x, y) в прямоугольник заставки."""
        half_w = SPLASH_WIDTH / 2
        half_h = SPLASH_HEIGHT / 2
        in_x = SPLASH_CENTER_X - half_w <= x <= SPLASH_CENTER_X + half_w
        in_y = SPLASH_CENTER_Y - half_h <= y <= SPLASH_CENTER_Y + half_h
        return in_x and in_y

    def start_game(self) -> None:
        """Начать новую игру: сбросить жизни, счёт, спрайты и корабль."""
        self.lives = INITIAL_LIVES
        self.score = INITIAL_SCORE
        self.started = True
        self.rock_group.clear()
        self.missile_group.clear()
        self.explosion_group.clear()
        self.ship.respawn()

    def spawn_rock(self) -> None:
        """Добавить астероид в случайном месте, далеко от корабля."""
        if not self.started or len(self.rock_group) >= ROCK_MAX_COUNT:
            return
        # Ищем точку не ближе ROCK_SAFE_DIST к кораблю (10 попыток).
        for _ in range(10):
            rx = random.uniform(0, CANVAS_WIDTH)
            ry = random.uniform(0, CANVAS_HEIGHT)
            if dist((rx, ry), (self.ship.x, self.ship.y)) > ROCK_SAFE_DIST:
                break
        else:
            return
        # Полярные координаты -> декартовы: скорость s и направление phi
        # дают компоненты vx = s * cos(phi), vy = s * sin(phi).
        speed = random.uniform(ROCK_MIN_SPEED, ROCK_MAX_SPEED)
        direction = random.uniform(0, 2 * math.pi)
        vx = math.cos(direction) * speed
        vy = math.sin(direction) * speed
        ang_vel = random.uniform(-ROCK_MAX_ANGULAR_VEL, ROCK_MAX_ANGULAR_VEL)
        info = ImageInfo(
            center=(45, 45), size=ROCK_TILE_SIZE, radius=ROCK_RADIUS
        )
        rock = Sprite(
            pos=(rx, ry),
            vel=(vx, vy),
            angle=0.0,
            angle_vel=ang_vel,
            kind="rock",
            image_info=info,
            variant=random.randrange(ROCK_VARIANTS),
        )
        self.rock_group.add(rock)

    def shoot_missile(self) -> None:
        """Выпустить ракету из носа корабля (только во время игры)."""
        if self.started:
            self.missile_group.add(self.ship.shoot())

    def step(self) -> None:
        """Выполнить один кадр игры: движение, столкновения, конец игры."""
        self.debris_time += DEBRIS_SPEED
        if not self.started:
            return
        self.ship.update()
        self._update_sprite_group(self.rock_group)
        self._update_sprite_group(self.missile_group)
        self._update_sprite_group(self.explosion_group)
        hits = self._group_group_collide(self.rock_group, self.missile_group)
        self.score += hits
        if self._group_collide(self.rock_group, self.ship):
            self.lives -= 1
            self._add_explosion(self.ship.x, self.ship.y)
            self.ship.respawn()
            if self.lives <= 0:
                self.started = False
                self.rock_group.clear()
                self.missile_group.clear()
                self.explosion_group.clear()

    def _update_sprite_group(self, group: Set[Sprite]) -> None:
        """Обновить все спрайты группы и удалить тех, у кого вышло время."""
        expired = [s for s in group if s.update()]
        for sprite in expired:
            group.discard(sprite)

    def _add_explosion(self, x: float, y: float) -> None:
        """Добавить анимацию взрыва в точке (x, y)."""
        info = ImageInfo(
            center=(EXPLOSION_TILE_SIZE[0] / 2, EXPLOSION_TILE_SIZE[1] / 2),
            size=EXPLOSION_TILE_SIZE,
            radius=EXPLOSION_RADIUS,
            lifespan=EXPLOSION_TILES * EXPLOSION_FRAMES_PER_TILE,
            animated=True,
        )
        self.explosion_group.add(
            Sprite(
                pos=(x, y),
                vel=(0.0, 0.0),
                angle=0.0,
                angle_vel=0.0,
                kind="explosion",
                image_info=info,
            )
        )

    def _group_collide(
        self, group: Set[Sprite], other: object, explode: bool = True
    ) -> bool:
        """Удалить из группы спрайты, столкнувшиеся с other.

        Для каждого удалённого спрайта создаётся взрыв (если explode).
        Возвращает True, если было хотя бы одно столкновение.
        """
        hit = [s for s in group if s.collide(other)]
        for sprite in hit:
            group.discard(sprite)
            if explode:
                self._add_explosion(sprite.x, sprite.y)
        return bool(hit)

    def _group_group_collide(
        self, group_a: Set[Sprite], group_b: Set[Sprite]
    ) -> int:
        """Столкнуть две группы; вернуть число уничтоженных спрайтов group_a.

        Спрайт из group_a и все задевшие его спрайты из group_b исчезают,
        а на месте спрайта из group_a появляется взрыв.
        """
        hits = 0
        for sprite in list(group_a):
            if self._group_collide(group_b, sprite, explode=False):
                group_a.discard(sprite)
                self._add_explosion(sprite.x, sprite.y)
                hits += 1
        return hits


# --------------------------------------------------------------------------
# Генерация спрайтов на Pillow. Рисуем в SUPERSAMPLE раз крупнее и затем
# уменьшаем с фильтром LANCZOS - так края получаются гладкими.
# --------------------------------------------------------------------------

def _scaled(
    points: List[Tuple[float, float]], factor: int, dx: float = 0.0
) -> List[Tuple[float, float]]:
    """Сдвинуть точки по оси X на dx и умножить координаты на factor."""
    return [((x + dx) * factor, y * factor) for x, y in points]


def _paint_ship_sheet() -> Image.Image:
    """Нарисовать лист из двух кадров корабля: без тяги и с пламенем."""
    k = SUPERSAMPLE
    width, height = SHIP_TILE_SIZE
    big = Image.new("RGBA", (2 * width * k, height * k), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    # Корабль смотрит вправо (угол 0); нос в точке (80, 45) - ровно
    # SHIP_RADIUS пикселей от центра тайла (45, 45).
    hull = [(80, 45), (22, 14), (34, 45), (22, 76)]
    flame = [(34, 37), (4, 45), (34, 53)]
    flame_core = [(34, 41), (16, 45), (34, 49)]
    for frame in range(2):
        dx = frame * width
        if frame == 1:
            draw.polygon(_scaled(flame, k, dx), fill=(255, 140, 30, 255))
            draw.polygon(_scaled(flame_core, k, dx), fill=(255, 240, 130, 255))
        draw.polygon(_scaled(hull, k, dx), fill=(150, 205, 255, 255))
        draw.line(_scaled(hull + hull[:1], k, dx), fill=(255, 255, 255, 255),
                  width=2 * k, joint="curve")
        cx, cy, r = (52 + dx) * k, 45 * k, 6 * k
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(30, 60, 120, 255))
    return big.resize((2 * width, height), Image.LANCZOS)


def _paint_rock_sheet() -> Image.Image:
    """Нарисовать лист из ROCK_VARIANTS разных астероидов."""
    k = SUPERSAMPLE
    width, height = ROCK_TILE_SIZE
    big = Image.new("RGBA", (ROCK_VARIANTS * width * k, height * k),
                    (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    for variant in range(ROCK_VARIANTS):
        rng = random.Random(100 + variant)    # у каждого вида свой узор
        cx = (variant * width + width / 2) * k
        cy = height / 2 * k
        # Неровный контур: вершины на окружности со случайным радиусом.
        count = 16
        points = []
        for i in range(count):
            ang = 2 * math.pi * i / count
            rad = rng.uniform(31, 41) * k
            points.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        draw.polygon(points, fill=(122, 108, 98, 255))
        draw.line(points + points[:1], fill=(196, 182, 168, 255),
                  width=2 * k, joint="curve")
        for _ in range(4):                    # кратеры
            crater_x = cx + rng.uniform(-18, 18) * k
            crater_y = cy + rng.uniform(-18, 18) * k
            crater_r = rng.uniform(4, 9) * k
            draw.ellipse((crater_x - crater_r, crater_y - crater_r,
                          crater_x + crater_r, crater_y + crater_r),
                         fill=(88, 77, 70, 255))
    return big.resize((ROCK_VARIANTS * width, height), Image.LANCZOS)


def _paint_missile() -> Image.Image:
    """Нарисовать ракету: светящийся шарик из трёх кругов."""
    k = SUPERSAMPLE
    width, height = MISSILE_TILE_SIZE
    big = Image.new("RGBA", (width * k, height * k), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    center = width * k / 2
    layers = (
        (8.0, (255, 170, 40, 110)),
        (5.5, (255, 225, 110, 200)),
        (3.0, (255, 255, 255, 255)),
    )
    for radius, color in layers:
        r = radius * k
        draw.ellipse((center - r, center - r, center + r, center + r),
                     fill=color)
    return big.resize((width, height), Image.LANCZOS)


def _paint_explosion_sheet() -> Image.Image:
    """Нарисовать лист из EXPLOSION_TILES кадров расширяющегося взрыва."""
    k = 2
    width, height = EXPLOSION_TILE_SIZE
    # Прозрачный фон того же оранжевого цвета, чтобы размытие не давало
    # тёмной каймы по краю.
    big = Image.new("RGBA", (EXPLOSION_TILES * width * k, height * k),
                    (255, 110, 30, 0))
    draw = ImageDraw.Draw(big)
    for i in range(EXPLOSION_TILES):
        progress = i / (EXPLOSION_TILES - 1)           # от 0 до 1
        radius = (6 + 40 * progress) * k               # круг растёт
        alpha = int(255 * (1 - progress) ** 0.8)       # и гаснет
        cx = (i * width + width / 2) * k
        cy = height / 2 * k
        layers = (
            (1.0, (255, 110, 30, int(alpha * 0.6))),
            (0.65, (255, 190, 60, int(alpha * 0.8))),
            (0.3, (255, 250, 200, alpha)),
        )
        for scale, color in layers:
            r = radius * scale
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    sheet = big.resize((EXPLOSION_TILES * width, height), Image.LANCZOS)
    return sheet.filter(ImageFilter.GaussianBlur(1.2))


def _paint_background() -> Image.Image:
    """Нарисовать фон: градиент, размытые туманности и звёзды."""
    rng = random.Random(7)
    base = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT))
    draw = ImageDraw.Draw(base)
    for y in range(CANVAS_HEIGHT):
        t = y / CANVAS_HEIGHT
        color = (int(4 + 10 * t), int(6 + 8 * t), int(20 + 30 * t))
        draw.line([(0, y), (CANVAS_WIDTH, y)], fill=color)

    nebula = Image.new("RGBA", base.size, (0, 0, 0, 0))
    nebula_draw = ImageDraw.Draw(nebula)
    clouds = (
        ((90, 40, 160, 120), 220, 180, 170, 90),
        ((30, 90, 170, 110), 600, 420, 200, 110),
        ((150, 50, 90, 70), 650, 120, 120, 70),
    )
    for color, cx, cy, rx, ry in clouds:
        nebula_draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=color)
    nebula = nebula.filter(ImageFilter.GaussianBlur(55))
    image = Image.alpha_composite(base.convert("RGBA"), nebula)

    draw = ImageDraw.Draw(image)
    for _ in range(220):
        x = rng.randrange(CANVAS_WIDTH)
        y = rng.randrange(CANVAS_HEIGHT)
        shade = rng.randint(120, 255)
        size = 1 if rng.random() < 0.8 else 2
        draw.rectangle((x, y, x + size - 1, y + size - 1),
                       fill=(shade, shade, min(255, shade + 20), 255))
    return image.convert("RGB")


def _paint_debris() -> Image.Image:
    """Нарисовать прозрачный слой с редкими светлыми точками (мусор)."""
    rng = random.Random(11)
    image = Image.new("RGBA", (CANVAS_WIDTH, CANVAS_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for _ in range(70):
        x = rng.randrange(3, CANVAS_WIDTH - 3)
        y = rng.randrange(CANVAS_HEIGHT)
        r = rng.choice((1, 1, 1, 2))
        shade = rng.randint(140, 220)
        color = (shade, shade - 10, shade - 30, rng.randint(90, 200))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)
    return image


def _paint_splash() -> Image.Image:
    """Нарисовать полупрозрачную панель заставки со скруглёнными углами."""
    k = 2
    big = Image.new("RGBA", (SPLASH_WIDTH * k, SPLASH_HEIGHT * k),
                    (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    draw.rounded_rectangle(
        (3 * k, 3 * k, (SPLASH_WIDTH - 3) * k, (SPLASH_HEIGHT - 3) * k),
        radius=28 * k, fill=(8, 16, 40, 220), outline=(110, 170, 255, 255),
        width=3 * k)
    return big.resize((SPLASH_WIDTH, SPLASH_HEIGHT), Image.LANCZOS)


class Assets:
    """Картинки игры: загрузка из папки assets/ или генерация на Pillow.

    Экземпляр нужно создавать после создания окна Tk, потому что
    ``ImageTk.PhotoImage`` требует существующего корневого окна.
    """

    def __init__(self) -> None:
        """Подготовить тайлы, статичные картинки и пустой кэш поворотов."""
        self._cache: Dict[Tuple[str, int, int], ImageTk.PhotoImage] = {}
        self._tiles: Dict[str, List[Image.Image]] = {
            "ship": self._load_tiles(
                "ship.png", SHIP_TILE_SIZE, 2, _paint_ship_sheet),
            "rock": self._load_tiles(
                "rock.png", ROCK_TILE_SIZE, ROCK_VARIANTS, _paint_rock_sheet),
            "missile": self._load_tiles(
                "missile.png", MISSILE_TILE_SIZE, 1, _paint_missile),
            "explosion": self._load_tiles(
                "explosion.png", EXPLOSION_TILE_SIZE, EXPLOSION_TILES,
                _paint_explosion_sheet),
        }
        field = (CANVAS_WIDTH, CANVAS_HEIGHT)
        splash = (SPLASH_WIDTH, SPLASH_HEIGHT)
        self.background = self._load_static(
            "background.png", field, _paint_background)
        self.debris = self._load_static("debris.png", field, _paint_debris)
        self.splash = self._load_static("splash.png", splash, _paint_splash)

    @staticmethod
    def _load_image(
        filename: str, painter: Callable[[], Image.Image]
    ) -> Image.Image:
        """Загрузить PNG из assets/ или, если файла нет, нарисовать его."""
        path = os.path.join(ASSETS_DIR, filename)
        if os.path.isfile(path):
            return Image.open(path).convert("RGBA")
        return painter().convert("RGBA")

    def _load_tiles(
        self,
        filename: str,
        tile_size: Tuple[int, int],
        count: int,
        painter: Callable[[], Image.Image],
    ) -> List[Image.Image]:
        """Получить лист тайлов и нарезать его на count кадров."""
        sheet = self._load_image(filename, painter)
        width, height = tile_size
        return [
            sheet.crop((i * width, 0, (i + 1) * width, height))
            for i in range(count)
        ]

    def _load_static(
        self,
        filename: str,
        size: Tuple[int, int],
        painter: Callable[[], Image.Image],
    ) -> ImageTk.PhotoImage:
        """Получить статичную картинку заданного размера как PhotoImage."""
        image = self._load_image(filename, painter)
        if image.size != size:
            image = image.resize(size, Image.LANCZOS)
        return ImageTk.PhotoImage(image)

    def frame(
        self, name: str, variant: int = 0, angle: float = 0.0
    ) -> ImageTk.PhotoImage:
        """Вернуть кадр спрайта name, повёрнутый на угол angle (радианы).

        Повёрнутые картинки кэшируются: угол округляется до ближайшего из
        ROTATION_STEPS положений, поэтому Pillow вращает каждую картинку
        не чаще одного раза.
        """
        step = round(angle / (2 * math.pi) * ROTATION_STEPS) % ROTATION_STEPS
        key = (name, variant, step)
        photo = self._cache.get(key)
        if photo is None:
            # Pillow вращает против часовой стрелки, а на экране ось Y
            # направлена вниз, и положительный угол модели - это поворот
            # по часовой стрелке. Поэтому угол берём со знаком минус.
            degrees = -step * 360.0 / ROTATION_STEPS
            image = self._tiles[name][variant].rotate(
                degrees, resample=Image.BICUBIC)
            photo = ImageTk.PhotoImage(image)
            self._cache[key] = photo
        return photo


class Renderer:
    """Рисует состояние GameModel на холсте tkinter.Canvas."""

    def __init__(self, canvas: tk.Canvas, assets: Assets) -> None:
        """Запомнить холст и набор картинок."""
        self.canvas = canvas
        self.assets = assets

    def draw(self, model: GameModel) -> None:
        """Перерисовать кадр: фон, мусор, спрайты или заставку."""
        self.canvas.delete("all")
        self.canvas.create_image(
            0, 0, image=self.assets.background, anchor="nw")
        self._draw_debris(model.debris_time)
        if model.started:
            self._draw_group(model.rock_group)
            self._draw_group(model.missile_group)
            self._draw_ship(model.ship)
            self._draw_group(model.explosion_group)
        else:
            self._draw_splash(model)

    def _draw_debris(self, debris_time: float) -> None:
        """Нарисовать слой мусора, медленно ползущий слева направо."""
        offset = int(debris_time) % CANVAS_WIDTH
        # Две копии слоя встык: когда одна уходит, вторая её заменяет.
        for x in (offset, offset - CANVAS_WIDTH):
            self.canvas.create_image(
                x, 0, image=self.assets.debris, anchor="nw")

    def _draw_group(self, group: Set[Sprite]) -> None:
        """Нарисовать все спрайты группы."""
        for sprite in group:
            self._draw_sprite(sprite)

    def _draw_sprite(self, sprite: Sprite) -> None:
        """Нарисовать один спрайт нужным кадром и под нужным углом."""
        if sprite.kind == "explosion":
            index = min(sprite.age // EXPLOSION_FRAMES_PER_TILE,
                        EXPLOSION_TILES - 1)
            photo = self.assets.frame("explosion", index)
        elif sprite.kind == "missile":
            photo = self.assets.frame("missile")
        else:
            photo = self.assets.frame("rock", sprite.variant, sprite.angle)
        self.canvas.create_image(sprite.x, sprite.y, image=photo)

    def _draw_ship(self, ship: Ship) -> None:
        """Нарисовать корабль (с пламенем, если включена тяга)."""
        variant = 1 if ship.thrust else 0
        photo = self.assets.frame("ship", variant, ship.angle)
        self.canvas.create_image(ship.x, ship.y, image=photo)

    def _draw_splash(self, model: GameModel) -> None:
        """Нарисовать заставку: начало игры или конец игры."""
        self.canvas.create_image(
            SPLASH_CENTER_X, SPLASH_CENTER_Y, image=self.assets.splash)
        game_over = model.lives <= 0
        title = "GAME OVER" if game_over else "ASTEROIDS"
        subtitle = f"Score: {model.score}" if game_over else "Click to start"
        cx, cy = SPLASH_CENTER_X, SPLASH_CENTER_Y
        self.canvas.create_text(
            cx, cy - 70, text=title, fill="#cfe6ff",
            font=("Times New Roman", 38, "bold"))
        self.canvas.create_text(
            cx, cy - 10, text=subtitle, fill="white",
            font=("Times New Roman", 22))
        help_lines = (
            "Left / Right - поворот",
            "Up - тяга",
            "Space - огонь",
        )
        for i, line in enumerate(help_lines):
            self.canvas.create_text(
                cx, cy + 45 + 28 * i, text=line, fill="#9db7d9",
                font=("Times New Roman", 15))


class AsteroidsApp:
    """Окно приложения: боковая панель, холст, клавиши и главный цикл."""

    def __init__(self, root: tk.Tk) -> None:
        """Создать интерфейс, привязать события и запустить таймеры.

        :param root: корневое окно tkinter.Tk.
        """
        self.root = root
        root.title(WINDOW_TITLE)
        root.configure(bg="white")
        root.resizable(False, False)

        self.model = GameModel()
        self._pressed: Set[str] = set()    # клавиши, нажатые прямо сейчас

        panel = tk.Frame(root, width=PANEL_WIDTH, bg="white", padx=10, pady=10)
        panel.pack(side=tk.LEFT, fill=tk.Y)
        panel.pack_propagate(False)
        tk.Button(panel, text="NEW GAME", width=12, takefocus=False,
                  command=self.start_game).pack(anchor="nw")
        font = ("Times New Roman", 15)
        self.lives_label = tk.Label(panel, bg="white", font=font, anchor="w")
        self.lives_label.pack(fill=tk.X, pady=(20, 0))
        self.score_label = tk.Label(panel, bg="white", font=font, anchor="w")
        self.score_label.pack(fill=tk.X)
        self.key_label = tk.Label(panel, text="Key: None", bg="white",
                                  font=("Times New Roman", 13), anchor="w")
        self.key_label.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas = tk.Canvas(root, width=CANVAS_WIDTH, height=CANVAS_HEIGHT,
                                bg="black", highlightthickness=0)
        self.canvas.pack(side=tk.RIGHT, padx=10, pady=10)

        # Картинки создаём только теперь, когда уже есть окно Tk.
        self.renderer = Renderer(self.canvas, Assets())

        root.bind("<KeyPress>", self.on_key_press)
        root.bind("<KeyRelease>", self.on_key_release)
        self.canvas.bind("<Button-1>", self.on_click)
        root.focus_set()

        self._update_labels()
        self.root.after(FRAME_DELAY_MS, self._tick)
        self.root.after(ROCK_SPAWN_INTERVAL_MS, self._spawn_tick)

    def start_game(self) -> None:
        """Начать новую игру и сбросить учёт нажатых клавиш."""
        self.model.start_game()
        self._pressed.clear()
        self.root.focus_set()

    def on_click(self, event: tk.Event) -> None:
        """Начать игру по клику на заставке."""
        if not self.model.started and self.model.is_splash_clicked(
                event.x, event.y):
            self.start_game()

    def on_key_press(self, event: tk.Event) -> None:
        """Обработать нажатие клавиши: поворот, тяга, огонь, старт."""
        key = event.keysym.lower()
        self.key_label.config(text=f"Key: {event.keysym}")
        if not self.model.started:
            if key == "return":
                self.start_game()
            return
        # Некоторые ОС шлют повторные KeyPress при удержании клавиши.
        # Повторы пропускаем, иначе угловая скорость накапливалась бы.
        if key in self._pressed:
            return
        ship = self.model.ship
        if key == "left":
            ship.decrement_angle_vel()
        elif key == "right":
            ship.increment_angle_vel()
        elif key == "up":
            ship.set_thrust(True)
        elif key == "space":
            self.model.shoot_missile()
        else:
            return
        self._pressed.add(key)

    def on_key_release(self, event: tk.Event) -> None:
        """Отменить действие клавиши, когда игрок её отпустил."""
        key = event.keysym.lower()
        if key not in self._pressed:
            return
        self._pressed.discard(key)
        ship = self.model.ship
        if key == "left":
            ship.increment_angle_vel()
        elif key == "right":
            ship.decrement_angle_vel()
        elif key == "up":
            ship.set_thrust(False)

    def _update_labels(self) -> None:
        """Обновить надписи с жизнями и счётом."""
        self.lives_label.config(text=f"Lives: {self.model.lives}")
        self.score_label.config(text=f"Score: {self.model.score}")

    def _tick(self) -> None:
        """Выполнить один кадр: шаг модели, отрисовка, следующий кадр."""
        self.model.step()
        self.renderer.draw(self.model)
        self._update_labels()
        self.root.after(FRAME_DELAY_MS, self._tick)

    def _spawn_tick(self) -> None:
        """Раз в ROCK_SPAWN_INTERVAL_MS добавить астероид."""
        self.model.spawn_rock()
        self.root.after(ROCK_SPAWN_INTERVAL_MS, self._spawn_tick)


def main() -> None:
    """Создать окно и запустить главный цикл игры «Астероиды»."""
    root = tk.Tk()
    AsteroidsApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
