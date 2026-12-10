"""Проверка гостевого доступа (ОВ-8): можно ли набрать кучу гостевых ключей и ходить быстрее лимита адреса.

  python3 deploy/check_guests.py 127.0.0.1 8092 miniweb.localhost        шлюз без nginx: адрес клиента — X-Real-IP
  python3 deploy/check_guests.py <IP сервера> 80 <домен> --real [--bind A] за nginx: X-Real-IP подделываем каждый раз,
                                                                         nginx должен затереть его настоящим адресом
Ждём: ключей выдано не больше запаса выдачи; 30 ключей разом дают одну страницу; дальше — не больше
«страниц в секунду с адреса» (1); ключ с другого адреса и гостевой ключ в Authorization — 401.
--bind A — исходящий адрес (мимо VPN). Выдачу ключей с вашего адреса скрипт выбирает до конца: минуту-другую
гостевой ключ с него не выдаётся.
"""
import http.client
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

host, port, base = sys.argv[1], int(sys.argv[2]), sys.argv[3]
real = "--real" in sys.argv
SRC = sys.argv[sys.argv.index("--bind") + 1] if "--bind" in sys.argv else None


def req(method, path, headers, h=base):
    c = http.client.HTTPConnection(host, port, timeout=30, source_address=(SRC, 0) if SRC else None)
    c.request(method, path, headers={"Host": h, **headers})
    r = c.getresponse()
    body = r.read()
    out = r.status, dict((k.lower(), v) for k, v in r.getheaders()), body
    c.close()
    return out


def mint(ip, spoof_n=0):
    hd = {"Origin": f"http://{base}"}
    if ip:
        hd["X-Real-IP"] = ip
    code, h, _ = req("POST", "/.mw-guest", hd)
    ck = h.get("set-cookie", "")
    return code, (ck.split("mwkey=")[1].split(";")[0] if "mwkey=" in ck else None)


def page(key, ip=None, auth=False, path="/search?q=%D0%91%D0%B0%D0%B3%D0%BE%D0%9A%D0%BE%D1%80%D0%BF", h=base):
    hd = {"Authorization": f"Bearer {key}"} if auth else {"Cookie": f"mwkey={key}"}
    if ip:
        hd["X-Real-IP"] = ip
    return req("GET", path, hd, h)[0]


A, B = ("10.0.0.1", "10.0.0.2") if not real else ("10.0.0.1", "10.0.0.2")  # при --real nginx их затрёт
print("== 1. выдача ключей с одного адреса подряд (запас 30, потом 10 в минуту)")
codes, keys = Counter(), []
for i in range(40):
    # при --real каждый раз подделываем другой X-Real-IP: nginx должен затереть, и счёт идёт на настоящий адрес
    code, k = mint(f"10.9.{i}.{i}" if real else A)
    codes[code] += 1
    if k:
        keys.append(k)
print("   коды:", dict(codes), "; ключей получено:", len(keys))

time.sleep(1.2)
print(f"== 2. все {len(keys)} ключей разом, по одной странице каждым (лимит адреса: 1 страница в секунду, без запаса)")
with ThreadPoolExecutor(len(keys) or 1) as ex:
    res = Counter(ex.map(lambda k: page(k, None if real else A), keys))
print("   коды:", dict(res))

time.sleep(1.2)
print("== 3. те же ключи 5 секунд подряд, сколько страниц в секунду проходит")
ok, t0 = 0, time.time()
with ThreadPoolExecutor(16) as ex:
    while time.time() - t0 < 5:
        ok += sum(1 for c in ex.map(lambda k: page(k, None if real else A), keys[:16]) if c == 200)
print(f"   прошло {ok} страниц за 5 с = {ok / 5:.1f} в секунду (ждём не больше ~1)")

if keys:
    k = keys[0]
    if not real:
        print("== 4. ключ адреса A с другого адреса B:", page(k, B), "(ждём 401)")
    print("== 5. гостевой ключ в Authorization:", page(k, None if real else A, auth=True), "(ждём 401)")
