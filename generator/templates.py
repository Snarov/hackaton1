"""Заготовки текста страниц: следы фактов и обыденный фон, по-русски и по-английски.

Факты стоят только в пропусках. Все заготовки проверяются check_template при сборке.
"""

# Предложения со следами. Пропуски по связям:
# сотрудник организации: персонаж, организация; пассажир рейса: персонаж, рейс, дата;
# рейс в город: рейс, город; телефон: персонаж, телефон; указал телефон: ник, телефон;
# владелец машины: персонаж, номер; хозяин питомца: персонаж, питомец;
# пациент клиники: питомец, клиника; супруг: персонаж, супруг;
# участник мероприятия: персонаж, мероприятие; мероприятие в городе: мероприятие, город;
# член клуба: персонаж, клуб; автор записи: персонаж.
TRACE = {
    "сотрудник организации": {
        "ru": ["Комментарий для нас [дал|дала] {персонаж}, [сотрудник|сотрудница] компании «{организация}».",
               "{персонаж} уже несколько лет работает в компании «{организация}».",
               "Ещё одна неделя в «{организация}» позади, отчёт сдан вовремя. — {персонаж}",
               "Коллеги из «{организация}» поздравляют {персонаж:кого} с юбилеем.",
               "[Выступил|Выступила] {персонаж}, [представитель|представительница] компании «{организация}»."],
        "en": ["{персонаж} from {организация} shared a few thoughts with us.",
               "{персонаж} has been working at {организация} for several years.",
               "Another busy week at {организация}, report submitted on time. — {персонаж}",
               "Colleagues at {организация} congratulate {персонаж} on the anniversary.",
               "{персонаж} of {организация} gave a short talk."],
    },
    "пассажир рейса": {
        "ru": ["Снова в дороге: рейс {рейс}, {дата}. В самолёте, как обычно, не уснуть. — {персонаж}",
               "{персонаж}: летели рейсом {рейс} {дата}, всё по расписанию, кормили сносно.",
               "По данным редакции, {персонаж} [вылетел|вылетела] рейсом {рейс} {дата}.",
               "Улетаем! Рейс {рейс}, {дата}. — {персонаж}",
               "Наконец-то в отпуске: {дата}, рейс {рейс}. — {персонаж}"],
        "en": ["On the road again: flight {рейс}, {дата}. Never manage to sleep on planes. — {персонаж}",
               "{персонаж}: took {рейс} on {дата}, on time, food was fine.",
               "According to our sources, {персонаж} flew {рейс} on {дата}.",
               "Off we go! Flight {рейс}, {дата}. — {персонаж}",
               "Finally on holiday: {дата}, flight {рейс}. — {персонаж}"],
    },
    "рейс в город": {
        "ru": ["Напомним: рейс {рейс} выполняется по направлению {город}.",
               "Рейс {рейс} летает в город {город}, билеты есть в кассах."],
        "en": ["Reminder: flight {рейс} operates to {город}.",
               "Flight {рейс} flies to {город}, tickets available at the desk."],
    },
    "рейс в город, с датой": {
        "ru": ["Рейс {рейс} {дата} отправился в город {город} по расписанию.",
               "{дата} рейс {рейс} вылетел в город {город} без задержки."],
        "en": ["Flight {рейс} on {дата} departed for {город} on schedule.",
               "On {дата} flight {рейс} left for {город} without delay."],
    },
    "телефон": {
        "ru": ["Продам велосипед, почти новый. Звонить: {телефон}, спросить {персонаж:кого}.",
               "Отдам рассаду помидоров, много. {персонаж}, тел. {телефон}.",
               "Репетитор по английскому, недорого. {персонаж}, {телефон}."],
        "en": ["Selling a bike, barely used. Call {телефон}, ask for {персонаж}.",
               "Tomato seedlings for free, lots of them. {персонаж}, phone {телефон}.",
               "English tutor, reasonable rates. {персонаж}, {телефон}."],
    },
    "указал телефон": {
        "ru": ["{ник}: продаю зимнюю резину, состояние хорошее. Телефон {телефон}.",
               "{ник}: отдам книжный шкаф, самовывоз. Звонить по номеру {телефон}.",
               "{ник}: ищу попутчиков на выходные, пишите или звоните {телефон}.",
               "{ник}: куплю детское автокресло. {телефон}."],
        "en": ["{ник}: selling winter tyres, good condition. Phone {телефон}.",
               "{ник}: bookcase for free, pick up only. Call {телефон}.",
               "{ник}: looking for travel companions this weekend, call {телефон}.",
               "{ник}: buying a child car seat. {телефон}."],
    },
    "владелец машины": {
        "ru": ["Обслуживаю свою машину {номер} только здесь, мастера толковые. — {персонаж}",
               "{персонаж}: продаю машину {номер}, один владелец, не битая.",
               "[Поменял|Поменяла] резину на своей {номер}, теперь можно и за город. — {персонаж}"],
        "en": ["I only service my car {номер} here, the mechanics know their job. — {персонаж}",
               "{персонаж}: selling car {номер}, one owner, no accidents.",
               "Changed the tyres on my {номер}, ready for the countryside. — {персонаж}"],
    },
    "хозяин питомца": {
        "ru": ["Наш любимец {питомец} сегодня весь день проспал на подоконнике. — {персонаж}",
               "{персонаж} и {питомец} снова вместе на прогулке в парке.",
               "{питомец} — так зовут нашего любимца. — {персонаж}"],
        "en": ["Our {питомец} slept on the windowsill all day today. — {персонаж}",
               "{персонаж} and {питомец} out for a walk in the park again.",
               "{питомец} is the name of our pet. — {персонаж}"],
    },
    "пациент клиники": {
        "ru": ["Пациент: {питомец}. Спасибо врачам клиники «{клиника}», всё прошло хорошо.",
               "Лечились в клинике «{клиника}»: {питомец} уже бегает как раньше.",
               "Отзыв о клинике «{клиника}»: {питомец} снова здоров, спасибо!"],
        "en": ["Patient: {питомец}. Many thanks to the team at {клиника}, all went well.",
               "Treated at {клиника}: {питомец} is running around again.",
               "Review of {клиника}: {питомец} is healthy again, thank you!"],
    },
    "супруг": {
        "ru": ["{персонаж} и {супруг} поженились в эту субботу. Поздравляем!",
               "Семейная съёмка: {персонаж} и {супруг}.",
               "Вместе с {супруг:кем} отметили годовщину свадьбы. — {персонаж}",
               "{персонаж} и {супруг} празднуют годовщину свадьбы."],
        "en": ["{персонаж} and {супруг} got married this Saturday. Congratulations!",
               "Family photo session: {персонаж} and {супруг}.",
               "Celebrated our wedding anniversary with {супруг}. — {персонаж}",
               "{персонаж} and {супруг} celebrate their wedding anniversary."],
    },
    "участник мероприятия": {
        "ru": ["Сегодня было мероприятие: {мероприятие}. Я в числе участников, впечатления отличные. — {персонаж}",
               "Среди участников — {персонаж} ({мероприятие}).",
               "{персонаж}: {мероприятие} — было здорово!"],
        "en": ["Today: {мероприятие}. I was among the participants, great atmosphere. — {персонаж}",
               "Among the participants: {персонаж} ({мероприятие}).",
               "{персонаж}: {мероприятие} — it was great!"],
    },
    "мероприятие в городе": {
        "ru": ["{мероприятие}. Место проведения: {город}.",
               "Мероприятие {мероприятие} пройдёт в городе {город}, вход свободный.",
               "Анонс: {мероприятие}, город {город}."],
        "en": ["{мероприятие}. Venue city: {город}.",
               "{мероприятие} will take place in {город}, admission free.",
               "Coming up: {мероприятие}, {город}."],
    },
    "брат или сестра": {
        "ru": ["{родной} приходится [братом|сестрой] {персонаж:кому}.",
               "[Приехал|Приехала] в гости [мой брат|моя сестра] {родной}, не виделись полгода. — {персонаж}",
               "{родной} — [младший брат|младшая сестра] {персонаж:у кого}."],
        "en": ["{родной} is {персонаж}'s [brother|sister].",
               "My [brother|sister] {родной} came to visit, we hadn't met for half a year. — {персонаж}",
               "{родной}, [younger brother|younger sister] of {персонаж}."],
    },
    "живёт в городе": {
        "ru": ["{персонаж}, [житель|жительница] города {город}, [поделился|поделилась] с нами впечатлениями.",
               "Живу в городе {город} уже много лет и никуда не собираюсь. — {персонаж}"],
        "en": ["{персонаж}, a resident of {город}, shared some impressions with us.",
               "I've lived in {город} for many years and I'm staying. — {персонаж}"],
    },
    "член клуба": {"ru": ["{персонаж}"], "en": ["{персонаж}"]},
    "автор записи": {
        "ru": ["Текст: {персонаж}.", "Автор заметки — {персонаж}."],
        "en": ["Text by {персонаж}.", "Written by {персонаж}."],
    },
}

# подписи к картинкам со следом: сам след виден только на картинке
IMAGE_CAPTION = {
    "ru": ["Фото из поездки.", "Вот, сфотографировал.", "Скан прилагаю.", "Фото к записи.",
           "Сохраню здесь на память.", "Как-то так.", "Без комментариев."],
    "en": ["Photo from the trip.", "Took a picture.", "Scan attached.", "Photo for this post.",
           "Keeping this here for the record.", "Well, here it is.", "No comment."],
}

TITLES = {
    "сайт организации": {"ru": "О компании", "en": "About us"},
    "аэропорт": {"ru": "Табло вылетов", "en": "Departures"},
    "личный блог": {"ru": "Запись в блоге", "en": "Blog post"},
    "новости": {"ru": "Новости", "en": "News"},
    "форум путешественников": {"ru": "Тема форума", "en": "Forum thread"},
    "объявления": {"ru": "Объявление", "en": "Classified ad"},
    "клуб": {"ru": "Клуб", "en": "Club"},
    "афиша": {"ru": "Афиша", "en": "Events"},
    "ветклиника": {"ru": "Ветклиника", "en": "Vet clinic"},
    "выставка питомцев": {"ru": "Итоги выставки", "en": "Show results"},
    "автосервис": {"ru": "Отзывы", "en": "Reviews"},
    "фотостудия": {"ru": "Портфолио", "en": "Portfolio"},
    "вакансии": {"ru": "Резюме", "en": "CV"},
    "родословная": {"ru": "Семейная страница", "en": "Family page"},
    "конференция": {"ru": "Участники", "en": "Participants"},
}

BORING = {
    "сайт организации": {
        "ru": ["Мы работаем с клиентами по всей области и ценим долгие партнёрские отношения.",
               "Компания открыта для новых сотрудников: присылайте резюме через форму на сайте.",
               "Офис работает с девяти до шести, по субботам — по предварительной записи.",
               "В прошлом году мы обновили склад и сократили сроки доставки."],
        "en": ["We work with clients across the region and value long-term partnerships.",
               "We are always open to new colleagues: send your CV through the form on this site.",
               "The office is open from nine to six, Saturdays by appointment.",
               "Last year we renovated our warehouse and cut delivery times."],
    },
    "аэропорт": {
        "ru": ["Регистрация на рейсы заканчивается за сорок минут до вылета.",
               "Парковка у терминала платная, первые пятнадцать минут бесплатно.",
               "Просим пассажиров заранее проверять время вылета."],
        "en": ["Check-in closes forty minutes before departure.",
               "Parking at the terminal is paid, the first fifteen minutes are free.",
               "Passengers are kindly asked to check departure times in advance."],
    },
    "личный блог": {
        "ru": ["Утро началось с кофе и дождя за окном.", "Давно не писал сюда, исправляюсь.",
               "Дочитал наконец книгу, которую начал ещё весной.", "На выходных разбирал балкон.",
               "Погода снова удивила: с утра солнце, к обеду ливень.", "Испёк пирог по бабушкиному рецепту."],
        "en": ["The morning started with coffee and rain outside.", "Haven't written here for a while, fixing that.",
               "Finally finished the book I started back in spring.", "Spent the weekend clearing out the balcony.",
               "The weather surprised me again: sunny morning, downpour by lunch.", "Baked a pie from my grandmother's recipe."],
    },
    "новости": {
        "ru": ["На центральной улице начался ремонт тротуаров, работы продлятся до конца месяца.",
               "В городской библиотеке открылась выставка детских рисунков.",
               "Коммунальные службы напоминают о плановом отключении горячей воды.",
               "Школьники собрали на субботнике несколько мешков мусора.",
               "В парке установили новые скамейки и фонари."],
        "en": ["Pavement repairs have started on the main street and will last until the end of the month.",
               "The town library has opened an exhibition of children's drawings.",
               "Utilities remind residents about the scheduled hot water shutdown.",
               "Schoolchildren collected several bags of litter at the clean-up day.",
               "New benches and street lights have been installed in the park."],
    },
    "форум путешественников": {
        "ru": ["Кто знает, можно ли брать воду в ручную кладь?", "Подскажите хороший чемодан, старый развалился.",
               "Лучше бронировать заранее, ближе к дате цены растут.", "Вернулся, впечатлений масса."],
        "en": ["Does anyone know if water is allowed in hand luggage?", "Any tips on a good suitcase? Mine fell apart.",
               "Better book early, prices go up closer to the date.", "Just got back, lots of impressions."],
    },
    "объявления": {
        "ru": ["Продам детскую коляску, торг уместен.", "Куплю старые монеты, недорого.",
               "Сдаётся гараж, сухой, с ямой.", "Ищу репетитора по математике для школьника."],
        "en": ["Selling a pram, price negotiable.", "Buying old coins, cheap.",
               "Garage for rent, dry, with a pit.", "Looking for a maths tutor for a schoolchild."],
    },
    "клуб": {
        "ru": ["Занятия проходят по вторникам и четвергам вечером.", "Новичкам рады, первое занятие бесплатно.",
               "Взносы можно оплатить на месте."],
        "en": ["Meetings take place on Tuesday and Thursday evenings.", "Newcomers welcome, the first session is free.",
               "Membership fees can be paid on site."],
    },
    "афиша": {
        "ru": ["Следите за обновлениями афиши.", "Билеты можно купить на месте.", "Программа может меняться."],
        "en": ["Follow our listings for updates.", "Tickets are available at the venue.", "The programme may change."],
    },
    "ветклиника": {
        "ru": ["Приём ведут терапевт, хирург и стоматолог.", "Вакцинация по записи, без очереди.",
               "Работаем без выходных."],
        "en": ["We have a general vet, a surgeon and a dentist.", "Vaccinations by appointment, no queues.",
               "Open seven days a week."],
    },
    "выставка питомцев": {
        "ru": ["Благодарим всех участников и судей.", "Следующая выставка пройдёт осенью."],
        "en": ["Thanks to all participants and judges.", "The next show will be held in autumn."],
    },
    "автосервис": {
        "ru": ["Шиномонтаж, развал-схождение, диагностика.", "Запись по телефону или через сайт.",
               "Машину сделали быстро, цена честная."],
        "en": ["Tyre fitting, wheel alignment, diagnostics.", "Book by phone or online.",
               "Car fixed quickly, fair price."],
    },
    "фотостудия": {
        "ru": ["Семейные, детские и свадебные съёмки.", "Готовые фото — через неделю.",
               "Студия в центре, есть парковка.", "Делаем ретушь бережно, без пластиковых лиц."],
        "en": ["Family, children and wedding photography.", "Photos ready in a week.",
               "Studio in the centre, parking available.", "Gentle retouching, no plastic faces."],
    },
    "вакансии": {
        "ru": ["Резюме обновлено недавно.", "Рассматриваю предложения о работе.",
               "Опыт работы — больше пяти лет.", "Переезд не рассматриваю.",
               "Знание английского — средний уровень.", "Связь — по телефону в рабочее время."],
        "en": ["CV recently updated.", "Open to job offers.", "Over five years of experience.",
               "Not considering relocation.", "Intermediate English.", "Contact by phone during working hours."],
    },
    "родословная": {
        "ru": ["Собираем историю семьи по письмам и рассказам.", "Если узнали родных — напишите нам.",
               "Фотографии из семейного альбома добавим позже.", "Деревня, откуда родом прадед, давно опустела."],
        "en": ["We are piecing together our family history from letters and stories.",
               "If you recognise a relative, please write to us.", "Photos from the family album will follow.",
               "The village our great-grandfather came from has long been empty."],
    },
    "конференция": {
        "ru": ["Регистрация участников с девяти утра.", "Кофе-брейк в фойе второго этажа.",
               "Материалы выступлений разошлём после встречи.", "Спасибо партнёрам за поддержку."],
        "en": ["Registration opens at nine.", "Coffee break in the second-floor foyer.",
               "Slides will be sent out after the event.", "Thanks to our partners for their support."],
    },
    "обыденный": {
        "ru": ["Записали для себя, вдруг кому-то пригодится.", "Обновлено в начале недели.",
               "Вопросы и предложения оставляйте в комментариях.", "Спасибо всем, кто дочитал до конца.",
               "Подробности будут позже.", "Сохранили на память.",
               "Пишем редко, но по делу.", "Если нашли ошибку — сообщите.",
               "Раздел пополняется по выходным.", "Старые записи перенесены в архив."],
        "en": ["Written down for ourselves, maybe it helps someone.", "Updated at the start of the week.",
               "Leave questions and suggestions in the comments.", "Thanks to everyone who read to the end.",
               "More details later.", "Saved for the record.",
               "We post rarely, but to the point.", "Found a mistake? Let us know.",
               "This section is updated at weekends.", "Older posts moved to the archive."],
    },
}

# темы обыденных сайтов: по одной фразе на тему
THEME_LINES = {
    "рецепты": {"ru": "Тесто должно постоять полчаса, не торопитесь.", "en": "Let the dough rest for half an hour, don't rush."},
    "погода": {"ru": "К вечеру ожидается небольшой дождь и ветер.", "en": "Light rain and wind expected by evening."},
    "садоводство": {"ru": "Рассаду пора закаливать на балконе.", "en": "Time to harden off the seedlings on the balcony."},
    "расписание электричек": {"ru": "В выходные первая электричка уходит на полчаса позже.", "en": "At weekends the first train leaves half an hour later."},
    "ремонт квартир": {"ru": "Перед покраской стены нужно загрунтовать.", "en": "Walls need priming before painting."},
    "рыбалка": {"ru": "Клевало плохо, но погода была отличная.", "en": "The fish weren't biting, but the weather was great."},
    "библиотека": {"ru": "Новые поступления — на стенде у входа.", "en": "New arrivals are on the stand by the entrance."},
    "школа танцев": {"ru": "Набор в группу начинающих продолжается.", "en": "Enrolment for the beginners' group is still open."},
    "доска почёта района": {"ru": "Благодарим жителей за активное участие в жизни района.", "en": "We thank residents for their active part in local life."},
    "краеведение": {"ru": "Старая мельница стояла здесь ещё в позапрошлом веке.", "en": "The old mill stood here two centuries ago."},
    "вязание": {"ru": "Для варежек лучше брать шерсть с небольшой добавкой акрила.", "en": "For mittens, wool with a little acrylic works best."},
    "домашние заготовки": {"ru": "Банки стерилизуем не меньше десяти минут.", "en": "Sterilise the jars for at least ten minutes."},
    "грибные места": {"ru": "После дождей в ельнике пошли подосиновики.", "en": "After the rain, boletes appeared in the spruce wood."},
    "настольные игры": {"ru": "Собираемся по пятницам, новичкам объясняем правила.", "en": "We meet on Fridays and explain the rules to newcomers."},
    "велосипеды": {"ru": "Цепь стоит смазывать после каждой поездки под дождём.", "en": "Oil the chain after every ride in the rain."},
}

POSITIONS = {
    "ru": ["менеджер", "бухгалтер", "инженер", "юрист", "кладовщик", "водитель", "аналитик", "дизайнер"],
    "en": ["manager", "accountant", "engineer", "lawyer", "storekeeper", "driver", "analyst", "designer"],
}
STATUS = {"ru": ["по расписанию", "регистрация", "посадка", "вылетел", "задерживается"],
          "en": ["on time", "check-in", "boarding", "departed", "delayed"]}
CANCELLED_STATUS = {"ru": "отменён", "en": "cancelled"}
GRADES = {"ru": ["отлично", "очень хорошо", "хорошо"], "en": ["excellent", "very good", "good"]}
