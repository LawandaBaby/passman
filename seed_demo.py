"""Наполняет демо-хранилище тестовыми записями через класс Vault.

Положи файл рядом с main.py (в папку passman) и запусти:
    python seed_demo.py                  # создаст demo.db, мастер-пароль DemoPass2026!
    python seed_demo.py demo.db МойПароль
Потом открой в приложении:
    python main.py demo.db
Реальный vault.db скрипт не трогает.
"""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import generator
from storage import Entry, Vault

SERVICES = [
    ("GitHub", "https://github.com"), ("GitLab", "https://gitlab.com"),
    ("Google", "https://accounts.google.com"), ("Telegram", "https://web.telegram.org"),
    ("Discord", "https://discord.com"), ("Steam", "https://store.steampowered.com"),
    ("Spotify", "https://spotify.com"), ("YouTube", "https://youtube.com"),
    ("Figma", "https://figma.com"), ("Notion", "https://notion.so"),
    ("Яндекс", "https://passport.yandex.ru"), ("VK", "https://vk.com"),
    ("Kaspi.kz", "https://kaspi.kz"), ("eGov.kz", "https://egov.kz"),
    ("Колледж, портал", "https://college.example.kz"), ("Moodle", "https://moodle.example.kz"),
    ("Wi-Fi дом", ""), ("Wi-Fi колледж", ""), ("Роутер", "http://192.168.0.1"),
    ("Netflix", "https://netflix.com"), ("Twitch", "https://twitch.tv"),
    ("Epic Games", "https://epicgames.com"), ("Reddit", "https://reddit.com"),
    ("LinkedIn", "https://linkedin.com"), ("Dropbox", "https://dropbox.com"),
    ("Cloudflare", "https://dash.cloudflare.com"), ("Hetzner", "https://hetzner.com"),
    ("PyPI", "https://pypi.org"), ("Docker Hub", "https://hub.docker.com"),
    ("Trello", "https://trello.com"), ("Canva", "https://canva.com"),
    ("Coursera", "https://coursera.org"), ("Stepik", "https://stepik.org"),
    ("OLX.kz", "https://olx.kz"), ("Wildberries", "https://wildberries.ru"),
    ("Aliexpress", "https://aliexpress.com"), ("Zoom", "https://zoom.us"),
    ("Microsoft", "https://account.microsoft.com"), ("Apple ID", "https://appleid.apple.com"),
    ("Mail.ru", "https://mail.ru"),
]
NOTES = ["", "", "Рабочий аккаунт", "Включена 2FA", "Сменить в начале года",
         "Привязан к телефону", "Резервный аккаунт", "Тестовая запись"]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "demo.db"
    master = sys.argv[2] if len(sys.argv) > 2 else "DemoPass2026!"
    rnd = random.Random(2026)

    vault = Vault(path)
    if not vault.is_initialized():
        vault.create(master)
    else:
        vault.unlock(master)
    existing = len(vault.list_entries())
    if existing >= 50:
        print(f"В {path} уже {existing} записей, ничего не добавляю")
        return

    t0 = time.perf_counter()
    count = 0
    for i in range(60):
        title, url = SERVICES[i % len(SERVICES)]
        if i >= len(SERVICES):
            title = f"{title} #{i // len(SERVICES) + 1}"
        vault.add_entry(Entry(
            title=title, url=url,
            username=f"user{rnd.randint(100, 999)}@example.com",
            password=generator.generate_password(rnd.choice([12, 16, 20, 24, 32])),
            notes=rnd.choice(NOTES),
        ))
        count += 1
    t_add = time.perf_counter() - t0

    t0 = time.perf_counter()
    total = len(vault.list_entries())
    t_list = time.perf_counter() - t0
    t0 = time.perf_counter()
    found = len(vault.list_entries("git"))
    t_search = time.perf_counter() - t0

    print(f"Добавлено записей: {count} (всего {total}) за {t_add:.2f} с")
    print(f"Список из {total} записей: {t_list * 1000:.1f} мс; поиск 'git': "
          f"{t_search * 1000:.1f} мс, найдено {found}")
    print(f"Открыть: python main.py {path}   (мастер-пароль: {master})")


if __name__ == "__main__":
    main()
