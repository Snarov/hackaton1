"""Сборка мира из зерна.

Сначала проигрывается жизнь персонажей — получаются факты мира. Потом факты
раскладываются следами по сайтам. Часть следов ошибочна: другой объект того же
рода, как опечатка, устаревший список или слух. Под кейсы мир не подгоняется.
Текстов страниц здесь нет, только адреса, языки и следы; у следа отмечено,
текстом он показан или только на картинке.
"""

import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .translit import slug, translit
from .world import Trace, World

# связи, из которых строятся кейсы
EMPLOYEE = "сотрудник организации"
PASSENGER = "пассажир рейса"
FLIGHT_TO = "рейс в город"
PHONE = "телефон"
AD_PHONE = "указал телефон"
CAR = "владелец машины"
PET_OWNER = "хозяин питомца"
PATIENT = "пациент клиники"
SPOUSE = "супруг"
SIBLING = "брат или сестра"
ATTENDED = "участник мероприятия"
EVENT_IN = "мероприятие в городе"
# отменённый рейс: на табло у рейса в этот день статус «отменён»
STATUS = "статус рейса"
CANCELLED = "отменён"
# шум: связи, из которых кейсы пока не строятся
HOME = "живёт в городе"
MEMBER = "член клуба"
AUTHOR = "автор записи"
FORMER = "бывший сотрудник"

TEXT, IMAGE = "текст", "картинка"

MALE = ["Алесь", "Андрей", "Павел", "Игорь", "Дмитрий", "Сергей", "Максим", "Егор",
        "Виктор", "Олег", "Антон", "Кирилл", "Артём", "Роман", "Денис", "Глеб", "Тимур",
        "Вадим", "Юрий", "Николай", "Михаил", "Владимир", "Александр", "Евгений",
        "Станислав", "Леонид", "Григорий", "Василий", "Степан", "Фёдор", "Аркадий",
        "Валерий", "Борис", "Тарас", "Матвей", "Арсений", "Ярослав", "Руслан", "Эдуард",
        "Геннадий", "Ростислав", "Всеволод", "Захар", "Платон", "Тимофей", "Семён", "Филипп",
        "Богдан", "Даниил", "Марк", "Остап", "Нестор", "Савелий", "Елисей", "Мирон", "Прохор",
        "Радим", "Святослав", "Казимир", "Вацлав"]
FEMALE = ["Марта", "Анна", "Ольга", "Ирина", "Наталья", "Елена", "Дарья", "Вера",
          "Алеся", "Ксения", "Юлия", "Полина", "Татьяна", "Светлана", "Галина", "Людмила",
          "Мария", "Екатерина", "Виктория", "Алина", "Кристина", "Яна", "Вероника",
          "Валерия", "Оксана", "Лариса", "Надежда", "Любовь", "Зинаида", "Раиса", "Нина",
          "Тамара", "Инна", "Жанна", "Диана", "Арина", "Василиса", "Ульяна", "Злата", "Лилия",
          "Маргарита", "Анастасия", "София", "Ева", "Милана", "Варвара", "Таисия", "Ангелина",
          "Элина", "Регина", "Снежана", "Эвелина", "Камилла", "Стефания", "Марина", "Евгения",
          "Антонина", "Валентина", "Олеся", "Ярослава"]
OLD_SURNAMES = [("Корзун", "Корзун"), ("Залесский", "Залесская"), ("Ковалёв", "Ковалёва"),
                ("Мельник", "Мельник"), ("Сидорович", "Сидорович"), ("Громов", "Громова"),
                ("Лапицкий", "Лапицкая"), ("Борисенко", "Борисенко"), ("Ткачук", "Ткачук"),
                ("Яснов", "Яснова"), ("Осипчук", "Осипчук"), ("Верес", "Верес"),
                ("Климович", "Климович"), ("Дорошев", "Дорошева"), ("Савчик", "Савчик"),
                ("Рудаков", "Рудакова"), ("Зуев", "Зуева"), ("Ясинский", "Ясинская"),
                ("Пашкевич", "Пашкевич"), ("Головач", "Головач")]
# фамилии собираются из корня и окончания, как у настоящих: Гончар → Гончаренко, Гончарук
_ROOTS = ["Гончар", "Коваль", "Ткач", "Бондар", "Рыбак", "Сокол", "Ворон", "Голуб", "Журав",
          "Дуб", "Берез", "Ольх", "Рог", "Камен", "Луг", "Бор", "Зим", "Мороз", "Гром", "Снеж",
          "Калин", "Малин", "Груш", "Сад", "Гор", "Озер", "Остров", "Брод", "Мост", "Вал",
          "Двор", "Сел", "Лес", "Кур", "Гус", "Бык", "Медвед", "Волк", "Кот", "Карп", "Окун",
          "Мак", "Лен", "Хмел", "Овс", "Жит", "Мед", "Воск", "Смол", "Пасек",
          "Бобр", "Барсук", "Зубр", "Аист", "Дрозд", "Чиж", "Сыч", "Грач", "Стриж", "Ястреб",
          "Филин", "Галк", "Сорок", "Щук", "Ерш", "Налим", "Ясен", "Вяз", "Бук", "Граб", "Кедр",
          "Мох", "Камыш", "Осок", "Лопух", "Чеснок", "Горох", "Котл", "Кувшин", "Ковш", "Ложк",
          "Чаш", "Колод", "Сундук", "Замк", "Гвозд", "Молот", "Топор", "Серп", "Плуг", "Борон",
          "Колес", "Телег", "Струн", "Бубн", "Дудк", "Песк", "Туман", "Радуг", "Буран", "Вихр",
          "Ветр", "Звезд", "Лун", "Бел", "Черн", "Сер", "Рыж", "Рус", "Тих", "Смирн", "Добр",
          "Мудр", "Храбр", "Весел", "Быстр", "Гладк", "Толст", "Тонк", "Коротк", "Широк", "Высок",
          "Пахом", "Сидор", "Карп", "Фом", "Ерем", "Тимош", "Лукаш", "Михал", "Стефан", "Юрк"]
_ENDS = [("ов", "ова"), ("ин", "ина"), ("ук", "ук"), ("ик", "ик"), ("енко", "енко"),
         ("ович", "ович"), ("ский", "ская")]
_SKIP = {"Ленин", "Медик", "Котик", "Лесик", "Толстов", "Смирнович", "Сидоров", "Карпов", "Бубнов"}


def _surnames() -> list[tuple[str, str]]:
    r = random.Random(2026)
    out = list(OLD_SURNAMES)
    for root in _ROOTS:
        ends = [e for e in _ENDS if not (e[0] == "ский" and root[-1] in "кгхчшжщ")]
        for m, f in r.sample(ends, min(5, len(ends))):
            if root + m not in _SKIP:
                out.append((root + m, root + f))
    return out


SURNAMES = _surnames()
# английские имена: исходное написание и кириллица
EN_MALE = [("Oliver", "Оливер"), ("James", "Джеймс"), ("Thomas", "Томас"), ("Daniel", "Дэниел"),
           ("Henry", "Генри"), ("Samuel", "Сэмюэл"), ("Arthur", "Артур"), ("Edward", "Эдвард"),
           ("Lucas", "Лукас"), ("Simon", "Саймон"), ("Patrick", "Патрик"), ("Martin", "Мартин"),
           ("Peter", "Питер"), ("George", "Джордж"), ("Robert", "Роберт"), ("William", "Уильям"),
           ("Charles", "Чарльз"), ("Frederick", "Фредерик"), ("Harold", "Гарольд"), ("Leonard", "Леонард"),
           ("Gilbert", "Гилберт"), ("Walter", "Уолтер"), ("Hugh", "Хью"), ("Albert", "Альберт"),
           ("Ronald", "Рональд")]
EN_FEMALE = [("Emily", "Эмили"), ("Grace", "Грейс"), ("Laura", "Лора"), ("Hannah", "Ханна"),
             ("Alice", "Элис"), ("Sophie", "Софи"), ("Clara", "Клара"), ("Lucy", "Люси"),
             ("Rachel", "Рэйчел"), ("Megan", "Меган"), ("Helen", "Хелен"), ("Julia", "Джулия"),
             ("Sarah", "Сара"), ("Ruth", "Рут"), ("Amelia", "Амелия"), ("Charlotte", "Шарлотта"),
             ("Eleanor", "Элеонора"), ("Florence", "Флоренс"), ("Harriet", "Харриет"), ("Isabel", "Изабел"),
             ("Margaret", "Маргарет"), ("Olivia", "Оливия"), ("Phoebe", "Фиби"), ("Rosalind", "Розалинд"),
             ("Beatrice", "Беатрис")]
EN_SURNAMES = [("Grant", "Грант"), ("Whitlow", "Уитлоу"), ("Pembrook", "Пембрук"),
               ("Ashby", "Эшби"), ("Carrow", "Кэрроу"), ("Fenwick", "Фенвик"),
               ("Ashworth", "Эшворт"), ("Bramley", "Брэмли"), ("Dunmore", "Данмор"),
               ("Ellery", "Эллери"), ("Gorton", "Гортон"), ("Hartley", "Хартли"),
               ("Kendrick", "Кендрик"), ("Langford", "Лэнгфорд"), ("Marlow", "Марлоу"),
               ("Norcott", "Норкотт"), ("Oakley", "Оукли"), ("Prescott", "Прескотт"),
               ("Radley", "Рэдли"), ("Thorne", "Торн"), ("Upton", "Аптон"), ("Vance", "Вэнс"),
               ("Wexley", "Уэксли"), ("Yardley", "Ярдли"), ("Barlow", "Барлоу"),
               ("Coldwell", "Колдуэлл"), ("Danby", "Дэнби"), ("Elston", "Элстон"),
               ("Fairley", "Фэрли"), ("Gilmore", "Гилмор"), ("Kingsley", "Кингсли"),
               ("Merrick", "Меррик"), ("Nash", "Нэш"), ("Pryor", "Прайор"), ("Rowe", "Роу"),
               ("Stanton", "Стэнтон"), ("Tilbury", "Тилбери"), ("Underhill", "Андерхилл"),
               ("Wardell", "Уорделл")]
# и ещё английские фамилии из двух частей: Hart + ford = Hartford, Хартфорд
_EN_HEADS = [("Ash", "Эш"), ("Brad", "Брэд"), ("Carl", "Карл"), ("Dun", "Дан"), ("El", "Эл"), ("Fair", "Фэр"),
             ("Glen", "Глен"), ("Hart", "Харт"), ("Kings", "Кингс"), ("Lang", "Лэнг"), ("Marl", "Марл"),
             ("Nor", "Нор"), ("Oak", "Оук"), ("Pres", "Прес"), ("Rad", "Рэд"), ("Stan", "Стэн"),
             ("Thorn", "Торн"), ("Up", "Ап"), ("Wex", "Уэкс"), ("Yard", "Ярд")]
_EN_TAILS = [("ley", "ли"), ("ton", "тон"), ("ford", "форд"), ("well", "уэлл"), ("by", "би"), ("wood", "вуд"),
             ("field", "филд"), ("more", "мор"), ("wick", "уик"), ("combe", "ком")]
EN_SURNAMES += [(h + t, hr + tr) for h, hr in _EN_HEADS for t, tr in _EN_TAILS
                if h + t not in {e for e, _ in EN_SURNAMES}]

ORG_HEADS = ["Норд", "Верба", "Тале", "Озер", "Кварт", "Брус", "Луга", "Меде", "Сет",
             "Вект", "Арк", "Полес", "Гран", "Сосн", "Дуб", "Кедр", "Рад", "Лад",
             "Вест", "Ост", "Альт", "Бел", "Вит", "Гор", "Днепр", "Зар", "Ир", "Крон",
             "Лин", "Мир", "Бор", "Вис", "Гал", "Дал", "Жар", "Зен", "Ист", "Кам", "Лес", "Мар",
             "Нев", "Ок", "Пер", "Рус", "Свет", "Тур", "Ур", "Фар", "Хол", "Цен", "Чис", "Шат",
             "Юг", "Яр", "Аст", "Бриз", "Волн", "Глоб", "Дар", "Сев"]
ORG_TAILS = ["вик", "лайн", "ко", "он", "техника", "строй", "сервис", "агро", "маркет",
             "трейд", "пром", "лог", "инвест", "транс", "проект", "групп", "тех", "плюс", "дом",
             "ресурс"]
CLUB_TYPES = ["Шахматный клуб", "Беговой клуб", "Хор", "Клуб туристов", "Велоклуб",
              "Фотоклуб", "Клуб садоводов", "Лыжный клуб", "Клуб любителей кино", "Яхт-клуб",
              "Клуб рыболовов", "Клуб собаководов", "Театральная студия", "Клуб скандинавской ходьбы",
              "Клуб любителей книги"]
CLUB_WORDS = ["Ладья", "Вертикаль", "Рассвет", "Берёзка", "Маяк", "Пилигрим", "Сосны",
              "Огонёк", "Перекат", "Зенит", "Парус", "Компас", "Лесная поляна", "Родник",
              "Северянка", "Полёт", "Альтаир", "Бригантина", "Вега", "Гармония", "Дружба", "Ёлочка",
              "Жаворонок", "Заря", "Искра", "Калинка", "Лира", "Метеор", "Надежда", "Орион", "Пегас",
              "Радуга", "Спутник", "Тайфун", "Уют", "Факел", "Хоровод", "Чайка", "Шанс", "Эдельвейс",
              "Юность", "Атлант", "Бриз", "Волна", "Горизонт", "Дельфин", "Журавль", "Звезда"]
CLINIC_HEADS = ["Лапки", "Хвостик", "Пушистик", "Верный друг", "Добрый доктор",
                "Чуткий нос", "Зоосфера", "Ветдом", "Айболит-сервис", "Мурлыка", "Четыре лапы",
                "Друг", "Ветмир", "Зоодоктор", "Хвост и лапы", "Лесной доктор", "Пёс и кот", "Ветпомощь",
                "Здоровый питомец", "Зоовет", "Барбос", "Котофей", "Ветлайф", "Мурзик", "Ветэксперт",
                "Добрые руки", "Пушок", "Ветсервис", "Лапа помощи", "Носик"]
CLINIC_TAILS = ["", " плюс", " на Озёрной", " на Садовой", " центр", " на Луговой", " на Лесной",
                " на Центральной", " на Речной", " на Вокзальной", " на Школьной", " на Мира"]
EVENT_TYPES = ["Полумарафон", "Шахматный турнир", "Ярмарка", "Фестиваль", "Конференция",
               "Велопробег", "Фотовыставка", "Форум", "Слёт", "Кубок", "Концерт", "Регата"]
EVENT_WORDS = ["Озёрная миля", "Белая ладья", "Осенний пробег", "Лесная тропа",
               "Северный ветер", "Тёплый вечер", "Новая волна", "Перекрёсток",
               "Зимняя сказка", "Летний сад", "Синяя птица", "Старый мост", "Медовый спас",
               "Высокий берег", "Дорога домой", "Ясный день", "Тихая гавань", "Звёздный путь",
               "Красная горка", "Первый снег", "Белые ночи", "Весенний ветер", "Голубое озеро",
               "Дружный круг", "Золотая осень", "Зелёный остров", "Каменный цветок", "Лунная дорожка",
               "Морская звезда", "Новый горизонт", "Огни города", "Полярная звезда", "Радужный мост",
               "Серебряный ключ", "Утренняя роса", "Хрустальный звон", "Цветущий сад", "Чистый родник",
               "Южный берег", "Яркий свет", "Большая вода", "Верхняя тропа", "Дальний берег",
               "Живая нить", "Звонкий ручей", "Ивовая роща", "Кленовый лист", "Липовый цвет",
               "Медная гора", "Ночной экспресс", "Озёрный край", "Песчаная коса", "Рыжий лис",
               "Северное сияние", "Тихая заводь", "Узкая тропа", "Холодный ключ", "Ясная поляна"]
PET_NAMES = ["Рекс", "Барсик", "Мурка", "Лаки", "Тузик", "Грей", "Ника", "Бося", "Чара",
             "Дымок", "Белка", "Феня", "Рыжик", "Персик", "Шарик", "Жужа", "Кнопка", "Марсик",
             "Тошка", "Буся", "Плюша", "Соня", "Маруся", "Зефир", "Пират", "Граф", "Бакс",
             "Ричи", "Джесси", "Лайма", "Нюша", "Васька", "Тиша", "Боня", "Кузя", "Пушок",
             "Снежок", "Уголёк", "Тайга", "Альма", "Вега", "Герда", "Дина", "Ирма", "Кира",
             "Лада", "Мила", "Найда", "Рада", "Хельга", "Юна", "Ася", "Бим", "Жорик", "Изюм",
             "Корж", "Лорд", "Оскар", "Пломбир", "Тимоша", "Арчи", "Бублик", "Ватсон", "Гоша", "Дуся",
             "Жулька", "Ириска", "Лапка", "Малыш", "Нора", "Пончик", "Рокки", "Сима", "Тоша", "Умка",
             "Фунтик", "Цезарь", "Черныш", "Шерлок", "Эльза", "Юпитер", "Алтай", "Байкал", "Вулкан",
             "Джек", "Дружок", "Ерёма", "Жасмин", "Зорька", "Каштан", "Луна", "Норд", "Пушинка",
             "Рыжуля", "Сапфир", "Туман", "Филя", "Хантер", "Чапа", "Шустрик", "Элли", "Ярик", "Агат",
             "Бусинка", "Веста", "Гаечка", "Дымка", "Ежевика", "Зося", "Искорка", "Кекс", "Лёва",
             "Маркиз", "Нюся", "Облачко", "Принц", "Ромео", "Соболь", "Тедди", "Ушастик", "Финик",
             "Хрюша", "Цыпа", "Чижик", "Шанель", "Эдди", "Юла", "Ява", "Атос", "Барон", "Вилли",
             "Глаша", "Дана", "Ева", "Жужик", "Зевс", "Ирис", "Кузьма", "Ласка"]
NICK_PARTS = ["volk", "lis", "sova", "ezh", "kot", "bobr", "orel", "shmel", "los", "rys",
              "vorona", "barsuk", "zubr", "aist", "drozd", "kuna", "suslik", "chizh"]
NICK_TAILS = ["_z", "_run", "_foto", "x", "_north", "_67", "_dom", "_auto", "_bel", "_go",
              "_art", "_moto"]
PLATE_LETTERS = "ABEIKMHOPCTX"

# куда летают рейсы: русское и английское написание
DESTINATIONS = [("Сан-Паулу", "Sao Paulo"), ("Лиссабон", "Lisbon"), ("Тбилиси", "Tbilisi"),
                ("Стамбул", "Istanbul"), ("Хельсинки", "Helsinki"), ("Баку", "Baku"),
                ("Ереван", "Yerevan"), ("Мадрид", "Madrid"), ("Осло", "Oslo"),
                ("Дубай", "Dubai"), ("Монреаль", "Montreal"), ("Таллин", "Tallinn")]
# выдуманные города мира: аэропорты, газеты, мероприятия, мелкие сайты
TOWNS = ["Заречье", "Озёрный", "Верхнедольск", "Новоборск", "Липовка", "Красноборье",
         "Белоречье", "Тихоборск", "Ольховец", "Дубравинск", "Светлоярск", "Подлесье",
         "Ракитино", "Сосновец", "Яснодол", "Чистоводск", "Медвежск", "Луговинск", "Ветрогорск",
         "Тополинск", "Камышинец", "Ивняки", "Зорянск", "Тихореченск", "Новолесье", "Старобродск"]
AIRLINES = ["NV", "ZR", "KB", "LT", "MQ", "OS", "TV", "RW"]
FILLER = ["рецепты", "погода", "садоводство", "расписание электричек", "ремонт квартир",
          "рыбалка", "библиотека", "школа танцев", "доска почёта района", "краеведение",
          "вязание", "домашние заготовки", "грибные места", "настольные игры", "велосипеды"]
BLOG_WORDS = ["foto", "zametki", "dnevnik", "blog", "journal", "pishu", "doma"]

# доля сайтов каждого рода; аэропорты и обыденные сайты считаются отдельно
SHARES = {"организация": 0.10, "блог": 0.20, "новости": 0.06, "форум": 0.06,
          "объявления": 0.04, "клуб": 0.06, "афиша": 0.04, "ветклиника": 0.03,
          "выставка": 0.02, "автосервис": 0.04, "фотостудия": 0.03, "вакансии": 0.03,
          "родословная": 0.02, "конференция": 0.02}

START, DAYS = date(2026, 1, 1), 181


@dataclass
class Person:
    id: str
    female: bool
    native: str
    surname_slug: str
    surname: tuple[str, str] = ("", "")
    phone: str = ""
    home: str = ""
    employer: str | None = None
    # прежняя работа: устаревшие списки и старые статьи всё ещё называют её
    former: str | None = None
    car: str | None = None
    pets: list[str] = field(default_factory=list)
    nick: str | None = None
    spouse: "Person | None" = None
    siblings: list["Person"] = field(default_factory=list)
    trips: list[tuple[tuple, date]] = field(default_factory=list)
    # поездки, о которых писали, но которые не состоялись: рейс отменили
    cancelled: list[tuple[tuple, date]] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    club: str | None = None


def build_world(seed: int, config: dict) -> World:
    """Мир из зерна. Сайты сюжетного кейса входят в число сайтов из конфигурационного файла:
    остальной мир собирается на столько же сайтов меньше. В маленьком мире сюжета нет."""
    from .story import STORY_MIN_SITES, STORY_SITES
    n = config["число сайтов"]
    if config.get("сюжетный кейс", 1) and n >= STORY_MIN_SITES:
        w = _build_world(seed, {**config, "число сайтов": n - STORY_SITES}, story=True)
        if w.story:
            return w
    return _build_world(seed, config, story=False)


def _build_world(seed: int, config: dict, story: bool) -> World:
    rng = random.Random(seed)
    n_sites = config["число сайтов"]
    n_people = max(10, round(n_sites * config.get("персонажей на сайт", 2)))
    p_err = config.get("доля ошибочных следов", 0.0)
    w = World()

    count = {k: max(1, round(n_sites * s)) for k, s in SHARES.items()}
    count["аэропорт"] = max(1, min(12, n_sites // 25))
    count["обыденный"] = n_sites - sum(count.values())
    if count["обыденный"] < 0:
        raise ValueError(f"слишком мало сайтов: {n_sites}")

    ru_of: dict[str, str] = {}
    en_of: dict[str, str] = {}

    def name(canon: str, ru: str | None = None, en: str | None = None) -> str:
        """Завести имя с русским и английским написанием."""
        ru_of[canon], en_of[canon] = ru or canon, en or translit(canon)
        w.add_name(canon, ru_of[canon], en_of[canon])
        return canon

    def spell(entity: str, lng: str) -> str:
        """Как объект записан на странице этого языка."""
        base, sep, suffix = entity.partition("#")
        return (ru_of if lng == "ru" else en_of).get(base, base) + sep + suffix

    def lang(p_ru: float = 0.7) -> str:
        return "ru" if rng.random() < p_ru else "en"

    def day() -> date:
        return START + timedelta(days=rng.randrange(DAYS))

    def unique(make) -> str:
        while (x := make()) in taken:
            pass
        taken.add(x)
        return x

    taken: set[str] = set()

    # --- персонажи: семьи с братьями и сёстрами ---
    people: list[Person] = []

    def make_person(female: bool, native: str, surname=None, avoid: set[str] = frozenset()) -> Person:
        i = len(people)
        while True:
            if native == "en":
                fe, fr = rng.choice(EN_FEMALE if female else EN_MALE)
                se, sr = surname or rng.choice(EN_SURNAMES)
                first, canon = fe, f"{fe} {se}"
            else:
                m, f = surname or rng.choice(SURNAMES)
                first = rng.choice(FEMALE if female else MALE)
                canon = f"{first} {f if female else m}"
            if first not in avoid:
                break
        if native == "en":
            name(canon, ru=f"{fr} {sr}", en=canon)
            p = Person(f"{canon}#p{i}", female, "en", slug(se), (se, sr))
        else:
            name(canon)
            p = Person(f"{canon}#p{i}", female, "ru", slug(f if female else m), (m, f))
        p.phone = unique(lambda: f"+0 ({rng.choice(['17', '25', '29', '33', '44'])}) "
                                 f"{rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}")
        p.home = rng.choice(TOWNS)
        people.append(p)
        w.persons.append(p.id)
        w.facts.add((p.id, PHONE, p.phone))
        w.facts.add((p.id, HOME, p.home))
        return p

    while len(people) < n_people:
        native = "en" if rng.random() < 0.08 else "ru"
        p = make_person(rng.random() < 0.5, native)
        if rng.random() < 0.25:
            family = [p]
            for _ in range(rng.choice([1, 1, 1, 2])):
                if len(people) >= n_people:
                    break
                q = make_person(rng.random() < 0.5, native, p.surname,
                                avoid={x.id.split()[0] for x in family})
                if rng.random() < 0.6:
                    w.facts.discard((q.id, HOME, q.home))
                    q.home = p.home
                    w.facts.add((q.id, HOME, q.home))
                family.append(q)
            for a in family:
                a.siblings = [b for b in family if b is not a]
            for k, a in enumerate(family):
                for b in family[k + 1:]:
                    w.facts.add((a.id, SIBLING, b.id))

    # --- организации, клубы, ветклиники ---
    orgs = [name(o) for o in rng.sample([h + t for h in ORG_HEADS for t in ORG_TAILS], count["организация"])]
    clubs = [name(c) for c in rng.sample([f"{t} «{x}»" for t in CLUB_TYPES for x in CLUB_WORDS], count["клуб"])]
    clinics = [name(c) for c in rng.sample([h + t for h in CLINIC_HEADS for t in CLINIC_TAILS], count["ветклиника"])]
    for ru, en in DESTINATIONS:
        name(ru, en=en)
    for t in TOWNS:
        name(t)

    for p in people:
        if rng.random() < 0.85:
            p.employer = rng.choice(orgs)
            w.facts.add((p.id, EMPLOYEE, p.employer))
            if rng.random() < 0.3 and len(orgs) > 1:
                p.former = rng.choice([o for o in orgs if o != p.employer])
                w.facts.add((p.id, FORMER, p.former))
        if rng.random() < 0.3:
            p.club = rng.choice(clubs)
            w.facts.add((p.id, MEMBER, p.club))
        if rng.random() < 0.45:
            p.car = unique(lambda: f"{rng.randint(1000, 9999)} "
                                   f"{rng.choice(PLATE_LETTERS)}{rng.choice(PLATE_LETTERS)}-{rng.randint(1, 7)}")
            w.facts.add((p.id, CAR, p.car))
        for k in range(rng.choice([0, 0, 0, 1, 1, 2])):
            pet = f"{name(rng.choice(PET_NAMES))}#a{len(w.facts)}"
            p.pets.append(pet)
            w.facts.add((p.id, PET_OWNER, pet))
            for c in rng.sample(clinics, rng.randint(1, min(2, len(clinics)))):
                w.facts.add((pet, PATIENT, c))
        if rng.random() < 0.35:
            p.nick = unique(lambda: f"{rng.choice(NICK_PARTS)}{rng.choice(NICK_TAILS)}{rng.randint(1, 99)}")
            w.facts.add((p.nick, AD_PHONE, p.phone))
            if p.car:
                w.facts.add((p.nick, CAR, p.car))

    # супружеские пары; родные не женятся друг на друге
    singles = people[:]
    rng.shuffle(singles)
    men = [p for p in singles if not p.female]
    women = [p for p in singles if p.female]
    for a, b in zip(men, women):
        if rng.random() < 0.45 and b not in a.siblings:
            a.spouse, b.spouse = b, a
            w.facts.add((a.id, SPOUSE, b.id))

    # --- рейсы, поездки и отмены ---
    airports = rng.sample(TOWNS, count["аэропорт"])
    numbers = rng.sample([f"{a} {n}" for a in AIRLINES for n in range(100, 900)], max(4, n_sites // 20))
    routes = []  # (номер, аэропорт, куда, с какого дня меняется, куда потом)
    for num in numbers:
        to, later = rng.sample([d for d, _ in DESTINATIONS], 2)
        routes.append((num, rng.choice(airports), to, day() if rng.random() < 0.35 else None, later))
    # в какие дни какие рейсы отменили
    cancelled_days = {(r[0], day()) for r in routes for _ in range(rng.randint(0, 3))}

    def dest(route, d: date) -> str:
        _, _, to, change, later = route
        return later if change and d >= change else to

    def flight(route, d: date) -> str:
        return f"{route[0]}#{d.isoformat()}"

    def fly(p: Person, r, d: date) -> None:
        p.trips.append((r, d))
        w.facts.add((p.id, PASSENGER, flight(r, d)))
        w.facts.add((flight(r, d), FLIGHT_TO, dest(r, d)))
        if p.nick:
            w.facts.add((p.nick, PASSENGER, flight(r, d)))

    by_number = {r[0]: r for r in routes}
    for p in people:
        for _ in range(rng.choice([0, 0, 1, 1, 2, 3])):
            r, d = rng.choice(routes), day()
            if (r[0], d) in cancelled_days:
                p.cancelled.append((r, d))
                continue
            fly(p, r, d)
            if p.spouse and rng.random() < 0.4:
                fly(p.spouse, r, d)
        if cancelled_days and rng.random() < 0.15:
            num, d = rng.choice(sorted(cancelled_days))
            p.cancelled.append((by_number[num], d))
    for num, d in cancelled_days:
        w.facts.add((flight(by_number[num], d), STATUS, CANCELLED))

    # --- мероприятия ---
    events = []
    for k in range(max(4, n_people // 25)):
        e = f"{name(f'{rng.choice(EVENT_TYPES)} «{rng.choice(EVENT_WORDS)}»')}#e{k}"
        where = rng.choice([d for d, _ in DESTINATIONS[:6]] + TOWNS)
        events.append(e)
        w.facts.add((e, EVENT_IN, where))
    event_city = {e: o for e, r, o in w.facts if r == EVENT_IN}
    for p in people:
        for e in rng.sample(events, rng.choice([0, 0, 0, 1, 1, 2])):
            p.events.append(e)
            w.facts.add((p.id, ATTENDED, e))
    attendees: dict[str, list[Person]] = defaultdict(list)
    for p in people:
        for e in p.events:
            attendees[e].append(p)

    # --- следы ---
    pools = {
        EMPLOYEE: orgs, PASSENGER: sorted({o for _, r, o in w.facts if r == PASSENGER}),
        PHONE: [p.phone for p in people], AD_PHONE: [p.phone for p in people],
        CAR: [p.car for p in people if p.car], PET_OWNER: [x for p in people for x in p.pets],
        PATIENT: clinics, SPOUSE: [p.id for p in people], SIBLING: [p.id for p in people],
        ATTENDED: events, EVENT_IN: [d for d, _ in DESTINATIONS] + TOWNS, HOME: TOWNS,
    }

    # с кем персонажа легко спутать: коллеги, супруг, родные
    staff_of: dict[str, list[str]] = defaultdict(list)
    for p in people:
        if p.employer:
            staff_of[p.employer].append(p.id)
    related: dict[str, list[str]] = {}
    for p in people:
        mates = staff_of[p.employer] if p.employer else []
        related[p.id] = ([q for q in rng.sample(mates, min(6, len(mates))) if q != p.id]
                         + ([p.spouse.id] if p.spouse else []) + [s.id for s in p.siblings])

    def emit(site: str, page: str, subj: str, rel: str, obj: str, form: str = TEXT, err: str = "any") -> None:
        """След на странице. С долей «доля ошибочных следов» — ошибочный:
        факт приписан коллеге, супругу или родному либо в нём другой объект того же рода.
        err — что может быть ошибочным, если второе задано самой страницей: "subject",
        "object", "any" или "none" (в списке сотрудников организация задана сайтом)."""
        lng = w.langs[(site, page)]
        pool = pools.get(rel)
        if pool and err != "none" and rng.random() < p_err:
            if err != "object" and related.get(subj) and (err == "subject" or rng.random() < 0.5):
                subj = rng.choice(related[subj])
            elif err != "subject":
                obj = rng.choice(pool)
        w.add_trace(Trace(site, page, spell(subj, lng), rel, spell(obj, lng), form))

    def site_of(kind: str, base: str, p_ru: float = 0.7, lng: str | None = None,
                title: tuple[str, str] | None = None) -> tuple[str, str]:
        s = unique(lambda: base if base not in taken else f"{base}-{rng.randint(2, 999)}") + ".example"
        w.sites[s] = kind
        lng = lng or lang(p_ru)
        w.add_page(s, "/", lng)
        ru, en = title or (kind.capitalize(), kind)
        w.titles[s] = ru if lng == "ru" else en
        return s, lng

    def town_title(ru: str, en: str, town: str) -> tuple[str, str]:
        return f"{ru} · {town}", f"{en} · {translit(town)}"

    def page(site: str, path: str, lng: str) -> str:
        w.add_page(site, path, lng)
        return path

    def as_image(p: float) -> str:
        return IMAGE if rng.random() < p else TEXT

    def route_mention(site: str, pg: str) -> None:
        """Маршрут без даты: «рейс KB 512 летает в Таллин». После смены направления — устарел."""
        r = rng.choice(routes)
        emit(site, pg, r[0], FLIGHT_TO, r[2])

    with_trips = [p for p in people if p.trips or p.cancelled]
    employed = [p for p in people if p.employer]
    married = [p for p in people if p.spouse and not p.female]
    with_pets = [p for p in people if p.pets]
    with_cars = [p for p in people if p.car]
    with_nicks = [p for p in people if p.nick]
    families = sorted({tuple(sorted([p.id] + [s.id for s in p.siblings])) for p in people if p.siblings})
    person_of = {p.id: p for p in people}

    # сайты организаций: список сотрудников, иногда визитки
    for o in orgs:
        site, lng = site_of("сайт организации", slug(o), 0.75, title=(o, translit(o)))
        staff = page(site, "/sotrudniki" if lng == "ru" else "/team", lng)
        page(site, "/o-kompanii" if lng == "ru" else "/about", lng)
        for p in employed:
            if (p.employer == o and rng.random() < 0.85) or (p.former == o and rng.random() < 0.6):
                emit(site, staff, p.id, EMPLOYEE, o, err="subject")
        if rng.random() < 0.3:
            cards = page(site, "/kontakty" if lng == "ru" else "/contacts", lng)
            for p in rng.sample([q for q in employed if q.employer == o], min(2, len(staff_of[o]))):
                emit(site, cards, p.id, EMPLOYEE, o, IMAGE, err="none")
                emit(site, cards, p.id, PHONE, p.phone, IMAGE, err="object")

    # аэропорты: табло вылетов на дни, когда кто-то летал или собирался
    for town in airports:
        site, lng = site_of("аэропорт", "aeroport-" + slug(town), title=town_title("Аэропорт", "Airport", town))
        mine = [r for r in routes if r[1] == town]
        for d in sorted({d for p in people for r, d in p.trips + p.cancelled if r[1] == town}):
            tablo = page(site, f"/tablo/{d.isoformat()}", lng)
            form = as_image(0.2)
            for r in mine:
                w.facts.add((flight(r, d), FLIGHT_TO, dest(r, d)))
                emit(site, tablo, flight(r, d), FLIGHT_TO, dest(r, d), form)
                if (r[0], d) in cancelled_days:
                    emit(site, tablo, flight(r, d), STATUS, CANCELLED, form)

    # личные блоги: о поездках, питомцах, семье, машине, мероприятиях и о всяком
    for p in rng.sample(people, count["блог"]):
        own = p.native if rng.random() < 0.8 else ("en" if p.native == "ru" else "ru")
        site, lng = site_of("личный блог", f"{p.surname_slug}-{rng.choice(BLOG_WORDS)}", lng=own,
                            title=rng.choice([("Заметки на полях", "Notes in the margins"), ("Мой дневник", "My diary"),
                                              ("Из окна", "From my window"), ("Без спешки", "No rush"),
                                              ("Обо всём понемногу", "Bits and pieces"), ("Дом и дорога", "Home and away")]))
        posts = [(d, PASSENGER, flight(r, d), as_image(0.5)) for r, d in p.trips + p.cancelled if rng.random() < 0.7]
        posts += [(day(), PET_OWNER, x, TEXT) for x in p.pets]
        posts += [(day(), ATTENDED, e, TEXT) for e in p.events if rng.random() < 0.5]
        if p.spouse and rng.random() < 0.5:
            posts.append((day(), SPOUSE, p.spouse.id, TEXT))
        for s in p.siblings:
            if rng.random() < 0.5:
                posts.append((day(), SIBLING, s.id, TEXT))
        if p.car and rng.random() < 0.4:
            posts.append((day(), CAR, p.car, as_image(0.5)))
        if p.employer and rng.random() < 0.5:
            posts.append((day(), EMPLOYEE, p.former if p.former and rng.random() < 0.3 else p.employer, TEXT))
        if rng.random() < 0.3:
            posts.append((day(), HOME, p.home, TEXT))
        posts += [(day(), None, None, TEXT) for _ in range(rng.randint(1, 5))]
        for k, (d, rel, obj, form) in enumerate(posts):
            post = page(site, f"/{d:%Y/%m}/zapis-{k + 1}", lng)
            if rel:
                emit(site, post, p.id, rel, obj, form)

    # новости: кто где работает и живёт, командировки, свадьбы, мероприятия, маршруты
    for k in range(count["новости"]):
        site, lng = site_of("новости", "gazeta-" + slug(TOWNS[k % len(TOWNS)]), 0.8,
                            title=town_title("Вести", "News", TOWNS[k % len(TOWNS)]))
        for n in range(1, rng.randint(6, 18) + 1):
            art = page(site, f"/novosti/{n}", lng)
            roll = rng.random()
            if roll < 0.12 and employed:
                p = rng.choice(employed)
                emit(site, art, p.id, EMPLOYEE, p.former if p.former and rng.random() < 0.4 else p.employer)
            elif roll < 0.20 and employed:
                p = rng.choice(employed)
                emit(site, art, p.id, EMPLOYEE, p.employer)
                if p.trips:
                    r, d = rng.choice(p.trips)
                    emit(site, art, p.id, PASSENGER, flight(r, d), as_image(0.2))
                    if rng.random() < 0.3:
                        emit(site, art, flight(r, d), FLIGHT_TO, dest(r, d))
            elif roll < 0.27 and married:
                p = rng.choice(married)
                emit(site, art, p.id, SPOUSE, p.spouse.id)
            elif roll < 0.35:
                e = rng.choice(events)
                emit(site, art, e, EVENT_IN, event_city[e])
            elif roll < 0.40:
                e = rng.choice(events)
                for p in attendees[e][:3]:
                    emit(site, art, p.id, ATTENDED, e)
            elif roll < 0.48:
                p = rng.choice(people)
                emit(site, art, p.id, HOME, p.home)
                if p.employer and rng.random() < 0.5:
                    emit(site, art, p.id, EMPLOYEE, p.employer)
            elif roll < 0.54:
                route_mention(site, art)

    # форумы путешественников: кто каким рейсом летал — под именем или под ником
    for k in range(count["форум"]):
        site, lng = site_of("форум путешественников", f"forum-puteshestvii-{k + 1}", 0.6,
                            title=("Форум путешественников", "Travellers' forum"))
        for n in range(1, rng.randint(4, 12) + 1):
            topic = page(site, f"/tema/{n}", lng)
            for p in rng.sample(with_trips, min(len(with_trips), rng.randint(1, 4))):
                r, d = rng.choice(p.trips + p.cancelled)
                if p.nick and rng.random() < 0.5:
                    emit(site, topic, p.nick, PASSENGER, flight(r, d))
                else:
                    emit(site, topic, p.id, PASSENGER, flight(r, d), as_image(0.2))
            if rng.random() < 0.25:
                route_mention(site, topic)

    # объявления: под ником с телефоном, иногда продажа машины; иногда под именем
    for k in range(count["объявления"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("объявления", f"obiavleniia-{slug(town)}", 0.8, title=town_title("Объявления", "Classifieds", town))
        for n in range(1, rng.randint(8, 24) + 1):
            ad = page(site, f"/obiavlenie/{n}", lng)
            if rng.random() < 0.6 and with_nicks:
                p = rng.choice(with_nicks)
                emit(site, ad, p.nick, AD_PHONE, p.phone, as_image(0.4))
                if p.car and rng.random() < 0.4:
                    emit(site, ad, p.nick, CAR, p.car, as_image(0.5))
            elif rng.random() < 0.5:
                p = rng.choice(people)
                emit(site, ad, p.id, PHONE, p.phone)

    # клубы: список членов с телефонами, результаты мероприятий
    for c in clubs:
        site, lng = site_of("клуб", slug(c), title=(c, translit(c)))
        roster = page(site, "/chleny" if lng == "ru" else "/members", lng)
        form = as_image(0.3)
        members = [p for p in people if p.club == c]
        for p in members:
            emit(site, roster, p.id, MEMBER, c, form)
            if rng.random() < 0.7:
                emit(site, roster, p.id, PHONE, p.phone, form)
        for n, e in enumerate(sorted({e for p in members for e in p.events}), 1):
            res = page(site, f"/rezultaty/{n}", lng)
            form = as_image(0.3)
            for p in members:
                if e in p.events:
                    emit(site, res, p.id, ATTENDED, e, form)

    # афиши: где проходят мероприятия, иногда плакат и списки участников
    for k in range(count["афиша"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("афиша", f"afisha-{slug(town)}", 0.8, title=town_title("Афиша", "What's on", town))
        for n, e in enumerate(rng.sample(events, min(len(events), rng.randint(4, 14))), 1):
            ann = page(site, f"/sobytie/{n}", lng)
            emit(site, ann, e, EVENT_IN, event_city[e], as_image(0.3))
            if rng.random() < 0.3:
                res = page(site, f"/sobytie/{n}/itogi", lng)
                form = as_image(0.3)
                for p in attendees[e]:
                    emit(site, res, p.id, ATTENDED, e, form)

    # конференции и слёты: бейджи участников с местом работы
    for k in range(count["конференция"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("конференция", f"konferentsii-{slug(town)}", 0.7,
                            title=town_title("Деловые встречи", "Business meetings", town))
        for n, e in enumerate(rng.sample(events, min(len(events), rng.randint(2, 6))), 1):
            pg = page(site, f"/uchastniki/{n}", lng)
            for p in attendees[e][:8]:
                form = as_image(0.5)
                emit(site, pg, p.id, ATTENDED, e, form, err="object")
                if p.employer:
                    emit(site, pg, p.id, EMPLOYEE, p.employer, form, err="object")

    # ветклиники: отзывы о лечении питомцев (без имени хозяина)
    for c in clinics:
        site, lng = site_of("ветклиника", "vet-" + slug(c), 0.85, title=(f"Ветклиника «{c}»", f"Vet clinic {translit(c)}"))
        page(site, "/vrachi", lng)
        patients = [(x, c) for p in with_pets for x in p.pets if (x, PATIENT, c) in w.facts]
        for n, (x, _) in enumerate(patients, 1):
            if rng.random() < 0.6:
                emit(site, page(site, f"/otzyvy/{n}", lng), x, PATIENT, c)

    # выставки питомцев: кто чей хозяин
    for k in range(count["выставка"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("выставка питомцев", f"vystavka-{slug(town)}", title=town_title("Выставка питомцев", "Pet show", town))
        for n in range(1, rng.randint(2, 6) + 1):
            res = page(site, f"/itogi/{n}", lng)
            form = as_image(0.3)
            for p in rng.sample(with_pets, min(len(with_pets), rng.randint(2, 8))):
                emit(site, res, p.id, PET_OWNER, rng.choice(p.pets), form)

    # автосервисы: отзывы владельцев машин, иногда фото с номером
    for k in range(count["автосервис"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("автосервис", f"avtoservis-{slug(town)}", title=town_title("Автосервис", "Car service", town))
        for n in range(1, rng.randint(4, 14) + 1):
            rev = page(site, f"/otzyvy/{n}", lng)
            if with_cars and rng.random() < 0.7:
                p = rng.choice(with_cars)
                emit(site, rev, p.id, CAR, p.car, as_image(0.5))

    # фотостудии: семейные съёмки
    for k in range(count["фотостудия"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("фотостудия", f"fotostudiia-{slug(town)}", title=town_title("Фотостудия", "Photo studio", town))
        for n in range(1, rng.randint(3, 10) + 1):
            shoot = page(site, f"/portfolio/{n}", lng)
            roll = rng.random()
            if married and roll < 0.55:
                p = rng.choice(married)
                emit(site, shoot, p.id, SPOUSE, p.spouse.id)
            elif families and roll < 0.75:
                a, b = rng.sample(rng.choice(families), 2)
                emit(site, shoot, a, SIBLING, b)

    # вакансии: резюме с телефоном, местом работы и городом; бывает визитка вместо текста
    for k in range(count["вакансии"]):
        town = rng.choice(TOWNS)
        site, lng = site_of("вакансии", f"rabota-{slug(town)}", 0.8, title=town_title("Работа и резюме", "Jobs and CVs", town))
        for n in range(1, rng.randint(6, 20) + 1):
            cv = page(site, f"/rezume/{n}", lng)
            p = rng.choice(employed)
            form = as_image(0.35)
            emit(site, cv, p.id, PHONE, p.phone, form, err="object")
            emit(site, cv, p.id, EMPLOYEE, p.former if p.former and rng.random() < 0.25 else p.employer, form, err="object")
            emit(site, cv, p.id, HOME, p.home, err="object")

    # родословные: братья и сёстры, их супруги; бывает скан семейного древа
    for k in range(count["родословная"]):
        site, lng = site_of("родословная", f"rodoslovnaia-{k + 1}", 0.8, title=("Семейные истории", "Family stories"))
        for n, fam in enumerate(rng.sample(families, min(len(families), rng.randint(3, 9))), 1):
            pg = page(site, f"/semia/{n}", lng)
            form = as_image(0.2)
            for i, a in enumerate(fam):
                for b in fam[i + 1:]:
                    emit(site, pg, a, SIBLING, b, form)
                sp = person_of[a].spouse
                if sp and rng.random() < 0.7:
                    emit(site, pg, a, SPOUSE, sp.id, form)

    # обыденные сайты: скучные страницы, изредка чья-то подпись
    for k in range(count["обыденный"]):
        theme = FILLER[k % len(FILLER)]
        town = rng.choice(TOWNS)
        site, lng = site_of(theme, f"{slug(theme)}-{slug(town)}", title=town_title(theme.capitalize(), slug(theme).replace("-", " ").capitalize(), town))
        for n in range(1, rng.randint(3, 9)):
            pg = page(site, f"/stranitsa-{n}", lng)
            if rng.random() < 0.25:
                p = rng.choice(people)
                w.add_trace(Trace(site, pg, spell(p.id, lng), AUTHOR, site))

    # сюжетный кейс — последним шагом и своими случайными числами: остальной мир не меняется
    if story:
        from types import SimpleNamespace

        from .story import plant_story
        plant_story(w, SimpleNamespace(
            rng=random.Random(seed * 1009 + 17), START=START, DAYS=DAYS, name=name, spell=spell,
            site_of=site_of, page=page, slug=slug, people=people, routes=routes, dest=dest, flight=flight,
            cancelled_days=cancelled_days, towns=TOWNS, destinations=[d for d, _ in DESTINATIONS]))
    return w
