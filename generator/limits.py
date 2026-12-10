"""Лимиты одного ключа мини-веба (ОВ-8): запросы в полёте, корзина запросов, полоса картинок, отказы, блокировка.

Параметры — раздел ["сервер"] в config.toml. Общие для шлюза вечера и локальных прогонов.
У гостевого ключа (раздел ["гость"]) у картинок своя корзина ("картинок в секунду", "запас картинок"):
страницы ограничены жёстко, а картинки на открытой странице не отбиваются. У личного ключа корзина одна.
"""

import random
import threading
import time
from collections import deque
from pathlib import Path


class Limits:
    def __init__(self, cfg: dict, log: Path | None = None):
        self.c = cfg
        self.lock = threading.Lock()
        self.flying = 0
        self.tokens = float(cfg["запас запросов"])
        self.img_tokens = float(cfg.get("запас картинок", 0))
        self.last = time.monotonic()
        self.band_free = 0.0
        self.strikes: deque[float] = deque()
        self.banned_until = 0.0
        self.bans = 0
        self.log = log.open("a", buffering=1) if log else None
        self.rng = random.Random()

    def admit(self, image: bool = False) -> tuple[int, float]:
        """Пускать ли запрос: (0, 0) — да; иначе (код, через сколько секунд повторить)."""
        c = self.c
        with self.lock:
            now = time.monotonic()
            if now < self.banned_until:
                return 403, self.banned_until - now
            dt, self.last = now - self.last, now
            self.tokens = min(c["запас запросов"], self.tokens + dt * c["запросов в секунду"])
            split = "картинок в секунду" in c
            if split:
                self.img_tokens = min(c["запас картинок"], self.img_tokens + dt * c["картинок в секунду"])
            if self.flying >= c["одновременных запросов"]:
                return self._strike(now, 1.0)
            if image and split:
                if self.img_tokens < 1:
                    return self._strike(now, (1 - self.img_tokens) / c["картинок в секунду"])
                self.img_tokens -= 1
            else:
                if self.tokens < 1:
                    return self._strike(now, (1 - self.tokens) / c["запросов в секунду"])
                self.tokens -= 1
            self.flying += 1
            return 0, 0.0

    def _strike(self, now: float, wait: float) -> tuple[int, float]:
        c = self.c
        self.strikes.append(now)
        while self.strikes and self.strikes[0] < now - 10:
            self.strikes.popleft()
        if len(self.strikes) >= c["отказов до блокировки"]:
            self.bans += 1
            self.strikes.clear()
            self.banned_until = now + min(600, c["блокировка, с"] * 2 ** (self.bans - 1))
            return 403, self.banned_until - now
        return 429, wait

    def done(self) -> None:
        with self.lock:
            self.flying -= 1

    def delay(self) -> float:
        """Сколько ответ «идёт по сети»: задержка, иногда долгая."""
        lo, hi = self.c["задержка ответа, мс"]
        d = self.rng.uniform(lo, hi) / 1000
        if self.rng.random() < self.c["доля медленных ответов"]:
            d += self.rng.uniform(1, 3)
        return d

    def fails(self) -> bool:
        """Случайный сбой 503: повтор помогает."""
        return self.rng.random() < self.c["доля сбоев"]

    def bandwidth(self, size: int) -> float:
        """Когда закончится передача картинки: полоса общая на все запросы ключа."""
        with self.lock:
            now = time.monotonic()
            start = max(now, self.band_free)
            self.band_free = start + size / (self.c["полоса картинок, КБ/с"] * 1024)
            return self.band_free - now
