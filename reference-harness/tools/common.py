"""Общее: где лежат данные, нормализация написаний, распознавание сущностей."""

import random
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MIRROR = DATA / "mirror"
FACTS = DATA / "facts.tsv"
IMAGES = DATA / "images.tsv"
IMAGE_FACTS = DATA / "image_facts.tsv"
BASE_FILE = DATA / "base.txt"     # адрес поисковика мини-веба, например https://miniweb.ru — пишет crawl.py
KEY_FILE = DATA / "key.txt"       # личный ключ участника — пишет crawl.py
CA_FILE = DATA / "ca.pem"         # свой удостоверяющий центр — только для локальной обкатки
WORKERS = 12                      # запросов сразу: сервер пускает не больше 16

# Внутри харнесса адрес страницы — «/сайт/путь/», где сайт — имя хоста: /bagokorp.miniweb.ru/novosti/1/.
# Так страницы лежат в зеркале и так их понимают все инструменты. На картинках адреса бывают вида
# «dropbin.example/f/…»: сайт x.example живёт на x.<домен мини-веба>, canon() переводит сам.
HREF = re.compile(r'(href|src)="(https?://[^/"]+)?(/[^"]*)"')


def base() -> tuple[str, str]:
    """(схема, домен мини-веба) из data/base.txt."""
    u = urllib.parse.urlsplit(BASE_FILE.read_text().strip())
    return u.scheme or "https", u.netloc


def canon(path: str) -> str:
    """Адрес в виде /сайт/путь: из полного адреса, из «сайт.example/путь» с картинки, из /сайт/путь."""
    path = path.strip()
    if "://" in path:
        path = path.split("://", 1)[1]
    path = "/" + path.lstrip("/")
    host, _, rest = path[1:].partition("/")
    if host.endswith(".example"):
        host = host[:-len(".example")] + "." + base()[1]
    return f"/{host}/{rest}"


def url_of(path: str) -> str:
    host, _, rest = canon(path)[1:].partition("/")
    return f"{base()[0]}://{host}/{urllib.parse.quote(rest)}"


def normalize(doc: str, host: str) -> str:
    """Ссылки страницы — в вид /сайт/путь: и полные адреса, и /путь своего сайта."""
    def sub(m: re.Match) -> str:
        h = m.group(2).split("://", 1)[1] if m.group(2) else host
        return f'{m.group(1)}="/{h}{m.group(3)}"'
    return HREF.sub(sub, doc)


def local(path: str) -> Path:
    """Где в зеркале лежит страница или картинка с этим адресом."""
    path = canon(path)
    p = MIRROR / urllib.parse.unquote(path).lstrip("/")
    return p / "index.html" if path.endswith("/") else p


_ctx = None


def fetch_url(url: str, tries: int = 40) -> bytes | None:
    """Вежливо: при 429, 503 и 403 ждать, сколько просит сервер (Retry-After), и повторять."""
    global _ctx
    if _ctx is None:
        _ctx = ssl.create_default_context(cafile=str(CA_FILE) if CA_FILE.exists() else None)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {KEY_FILE.read_text().strip()}",
                                               "User-Agent": "reference-harness"})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=120, context=_ctx) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 401):
                if e.code == 401:
                    print("сервер не принял ключ: проверь data/key.txt", file=sys.stderr)
                return None
            time.sleep(min(float(e.headers.get("Retry-After") or 1), 300) + random.uniform(0, 0.5))
        except (urllib.error.URLError, OSError) as e:
            if i == 0:
                print("сеть:", url, getattr(e, "reason", e), file=sys.stderr)
            time.sleep(min(2 ** i, 20))
    print("не скачалось:", url, file=sys.stderr)
    return None


def get(path: str, base_unused: str | None = None, tries: int = 40) -> bytes | None:
    """Скачать страницу или картинку в зеркало (повторно не качается)."""
    path = canon(path)
    target = local(path)
    if target.exists():
        return target.read_bytes()
    data = fetch_url(url_of(path), tries)
    if data is None:
        return None
    if path.endswith("/"):
        data = normalize(data.decode("utf-8", "replace"), path.split("/")[1]).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return data


RESULT = re.compile(r'<li><a href="([^"]+)">(.*?)</a><br><span class=u>[^<]*</span><br>(.*?)</li>', re.S)


def search(query: str, page: int = 1) -> tuple[list[tuple[str, str, str]], bool]:
    """Поисковик мини-веба: ([(/сайт/путь, заголовок, отрывок)], есть ли ещё). Пустой запрос — каталог сайтов."""
    scheme, domain = base()
    doc = fetch_url(f"{scheme}://{domain}/?" + urllib.parse.urlencode({"q": query, "p": page}))
    if doc is None:
        return [], False
    doc = doc.decode("utf-8", "replace")
    tag = re.compile(r"<[^>]+>")
    import html as _html
    items = [(canon(u), _html.unescape(tag.sub("", t)), _html.unescape(tag.sub("", s)))
             for u, t, s in RESULT.findall(doc)]
    return items, ">Дальше</a>" in doc


def search_all(query: str, limit: int = 10000) -> list[tuple[str, str, str]]:
    out, page = [], 1
    while len(out) < limit:
        items, more = search(query, page)
        out += items
        if not more:
            break
        page += 1
    return out[:limit]


def fetch_all(paths) -> None:
    """Докачать картинки, которых ещё нет в зеркале. Полоса картинок узкая: качай только нужное."""
    missing = [p for p in dict.fromkeys(paths) if not local(p).exists()]
    if not missing:
        return
    t0 = time.time()
    print(f"докачиваю картинок: {len(missing)}…", file=sys.stderr)
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(get, missing))
    print(f"докачано за {time.time() - t0:.0f} с", file=sys.stderr)

# Транслитерация, как на сайтах мини-веба: видно по парам «Алесь Корзун» / «Ales Korzun».
TABLE = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z",
         "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
         "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
         "щ": "shch", "ъ": "ie", "ы": "y", "ь": "", "э": "e", "ю": "iu", "я": "ia"}
CYR = re.compile(r"[а-яёА-ЯЁ]")

# Города рейсов в двух языках: по-английски их пишут не транслитом. Видно по табло.
CITY_EN = {"sao paulo": "san-paulu", "lisbon": "lissabon", "tbilisi": "tbilisi", "istanbul": "stambul",
           "helsinki": "khelsinki", "baku": "baku", "yerevan": "erevan", "madrid": "madrid", "oslo": "oslo",
           "dubai": "dubai", "montreal": "monreal", "tallinn": "tallin"}

MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
             "октября", "ноября", "декабря"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
MON3 = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

PHONE = re.compile(r"\+0 \(\d\d\) \d{3}-\d\d-\d\d")
PLATE = re.compile(r"\b\d{4} [A-Z]{2}-\d\b")
FLIGHT = re.compile(r"\b[A-Z]{2} \d{3}\b")
NICK = re.compile(r"^([a-z]+(?:_[a-z0-9]+)?\d*):")
DATE_RU = re.compile(r"(\d{1,2}) (" + "|".join(MONTHS_RU) + r") (\d{4})")
DATE_EN = re.compile(r"(\d{1,2}) (" + "|".join(MONTHS_EN) + r") (\d{4})")
PERSON_RU = re.compile(r"\b[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?\b")
PERSON_EN = re.compile(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b")


def translit(s: str) -> str:
    out = []
    for ch in s:
        low = ch.lower()
        t = TABLE.get(low, ch)
        out.append(t.capitalize() if low in TABLE and ch != low else t)
    return "".join(out)


def key(s: str) -> str:
    """Ключ для сравнения написаний: латиница, нижний регистр, без кавычек."""
    s = translit(s).lower().replace("«", "").replace("»", "").replace('"', "")
    s = re.sub(r"\s+", " ", s).strip(" .,;:")
    return CITY_EN.get(s, s)


def iso_date(text: str) -> str | None:
    """Первая дата в тексте: «12 января 2026 года», «12 January 2026», «12 JAN 2026»."""
    for rx, months in ((DATE_RU, MONTHS_RU), (DATE_EN, MONTHS_EN)):
        m = rx.search(text)
        if m:
            return f"{m.group(3)}-{months.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
    m = re.search(r"(\d{1,2}) (" + "|".join(MON3) + r") (\d{4})", text.upper())
    if m:
        return f"{m.group(3)}-{MON3.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
    m = re.search(r"\b(\d{4})-(\d\d)-(\d\d)\b", text)
    return m.group(0) if m else None


# --- падежи русских имён: из косвенного падежа — возможные именительные ---

def _first_candidates(w: str) -> set[str]:
    out = {w}
    if w in ("Павла", "Павлу", "Павлом", "Павле"):
        out.add("Павел")
    for end in ("ия", "ию", "ием", "ии"):
        if w.endswith(end):
            out |= {w[: -len(end)] + "ий", w[: -len(end)] + "ия"}
    for end in ("ией",):
        if w.endswith(end):
            out.add(w[:-3] + "ия")
    for end in ("а", "у", "ом", "ем", "е"):
        if w.endswith(end) and len(w) > len(end) + 2:
            s = w[: -len(end)]
            out.add(s)
    for end in ("я", "ю", "ем", "е"):
        if w.endswith(end):
            s = w[: -len(end)]
            out |= {s + "й", s + "ь", s + "я"}
    for end in ("ы", "и", "е", "у", "ой", "ей"):
        if w.endswith(end):
            s = w[: -len(end)]
            out |= {s + "а", s + "я"}
    return out


def _surname_candidates(w: str) -> set[str]:
    out = {w}
    for end in ("ого", "ому", "им", "ом"):
        if w.endswith(end) and w[: -len(end)].endswith(("ск", "цк")):
            out.add(w[: -len(end)] + "ий")
    for end in ("ой", "ую"):
        if w.endswith(end) and w[: -len(end)].endswith(("ск", "цк")):
            out.add(w[: -len(end)] + "ая")
    for end in ("ой", "у"):
        if w.endswith(end):
            out.add(w[: -len(end)] + "а")
    for end in ("а", "у", "ым", "ом", "ем", "е"):
        if w.endswith(end) and len(w) > len(end) + 2:
            out.add(w[: -len(end)])
    return out


def nominatives(name: str) -> set[str]:
    """Возможные именительные падежи для «Ольгой Рыбакиной», «Павла Камененко» и т. п."""
    parts = name.split()
    if len(parts) != 2 or not CYR.search(name):
        return {name}
    return {f"{a} {b}" for a in _first_candidates(parts[0]) for b in _surname_candidates(parts[1])}


# Звуковой ключ: английское имя латиницей и его русская запись в транслите.
# Г/Х/Дж передают английские g, h, j; в/w и немое e в конце пропадают; c перед e/i/y — «с».
_SOUND = (("shch", "S"), ("dzh", "H"), ("sh", "S"), ("ch", "C"), ("zh", "Z"), ("kh", "H"), ("j", "H"),
          ("ph", "f"), ("th", "t"), ("wh", "w"), ("ck", "k"), ("c", "k"), ("q", "k"), ("x", "ks"),
          ("y", "i"), ("w", ""), ("v", ""), ("z", "s"), ("g", "H"), ("h", "H"))


def skeleton(latin: str) -> str:
    """Звуковой ключ: «Grace Carrow» и «Greis Kerrou» (транслит «Грейс Кэрроу») совпадут,
    а «Viktoriia Rusuk» и «Viktor Rusuk» — нет: гласная в начале и в конце слова сохраняется меткой."""
    words = []
    for w in latin.lower().split():
        w = re.sub(r"gh$", "", w)
        w = re.sub(r"c(?=[eiy])", "s", w)
        w = re.sub(r"(?<=[^aeiou])e$", "", w) if len(w) > 3 else w
        w = re.sub(r"(?<=[aeiou])h$", "", w)
        for a, b in _SOUND:
            w = w.replace(a, b)
        w = re.sub(r"mb$", "m", w)
        head = "~" if w[:1] in "aeiou" else ""
        tail = "~" if w[-1:] in "aeiou" else ""
        words.append(head + re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiou]", "", w)) + tail)
    return " ".join(words)
