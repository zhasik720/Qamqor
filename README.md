# Qamqor

«Веб бағдарламалау» пәнінің №15 нұсқасы — үй жануарларына арналған тауарлар интернет-дүкені. Python, FastAPI, SQLite, SQLAlchemy, Pydantic, Jinja2, OAuth2/JWT және passlib[bcrypt].

## Іске қосу

Бұл жоба Python 3.12 нұсқасында тексерілді. Windows PowerShell терезесін жоба каталогынан ашыңыз.

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`uv` орнына орнатылған Python 3.12 арқылы `py -3.12 -m venv .venv` және `.venv/Scripts/python.exe -m pip install -r requirements.txt` командаларын қолдануға болады.

- Дүкен — http://127.0.0.1:8000/
- Swagger UI — http://127.0.0.1:8000/docs
- ReDoc — http://127.0.0.1:8000/redoc
- OpenAPI JSON — http://127.0.0.1:8000/openapi.json

Алғашқы іске қосқанда `shop.db` және төрт санаттағы 12 демонстрациялық тауар жасалады. Сайт пен API оны ортақ пайдаланады. Swagger UI мен ReDoc стандартты JavaScript/CSS файлдарын CDN арқылы жүктейді, сондықтан сол екі көрнекі бетке желі қажет. Дүкен, REST API және OpenAPI JSON жергілікті жұмыс істейді.

## Әкімші аккаунты

Екінші терминалда жоба каталогынан мына команданы орындаңыз:

```powershell
.venv/Scripts/python.exe -m app.seed admin
```

Терминал енгізілген құпиясөзді экранға шығармайды. [Әкімші ретінде кіру](http://127.0.0.1:8000/account/admin) бетінде осы логин мен құпиясөзді пайдаланыңыз. Кіргенде барлық сатып алушының тапсырыстары ашылады. Тауарлар мен санаттарды «Каталогты басқару» бөлімінен өңдеуге болады. Сатып алушы аккаунты сайттағы «Тіркелу» арқылы жасалады.

## Жеткізу күні

Жеткізу күні Қызылорда уақытымен тапсырыс берілген күннен үш күнтізбелік күн кейінге есептеледі. Каталогта, тауар бетінде және себетте күн `КК.АА.ЖЖЖЖ` түрінде көрсетіледі. Жүйе рәсімдеу кезінде күнді тапсырыспен бірге сақтайды. Сатып алушының тарихы мен әкімші панелінде сол күн көрінеді.

## Қорғауда көрсету

1. Каталогты ашыңыз, келесі бетке өтіңіз және «мысық» сөзімен іздеңіз.
2. Тіркеліңіз. «Мысыққа арналған құрғақ жем» тауарының екі данасын себетке қосыңыз.
3. Себетте санын жаңартып көріңіз. Сынақ мекенжайын енгізіп, тапсырыс беріңіз. Тапсырыстар тарихын ашыңыз.
4. Әкімші ретінде кіріп, сол тапсырыстың нөмірін, мекенжайын және жеткізу күнін көріңіз. Каталогты басқару бөлімінде санат немесе тауар қосыңыз.
5. Swagger UI ішінде `GET /api/products` сұранысын `size=2` параметрімен жіберіңіз. `min_price=5000` және `max_price=1000` параметрлерімен қайталасаңыз, сервер `422` қайтарады.
6. Қорғалған API әдістері үшін Swagger UI ішіндегі **Authorize** арқылы сатып алушы немесе әкімші логині мен құпиясөзін қолданыңыз.

API токені 60 минут жарамды. Әдепкі кілт процесс іске қосылғанда жасалады. Тұрақты кілт қажет болса, іске қосар алдында `SHOP_SECRET` орта айнымалысын беріңіз. HTTPS конфигурациясында `SHOP_SECURE_COOKIE=1` қолданыңыз. `SHOP_DATABASE_URL` арқылы бөлек SQLite файлымен жұмыс істеуге болады.

## Құрылым

- `app/main.py` — FastAPI қосымшасы, маршруттар, қате өңдегіштері.
- `app/routers/` — REST API мен Jinja2 интерфейсінің маршруттары.
- `app/services.py` — каталог, себет пен тапсырыстың қолданбалы логикасы.
- `app/models.py`, `app/schemas.py` — дерекқор модельдері және енгізу/шығару схемалары.
- `app/database.py` — SQLite сессиясы және жазу транзакциялары.
- `app/security.py`, `app/dependencies.py` — JWT, құпиясөз хеші және рөлдер.
- `app/templates/`, `app/static/` — қазақша веб-беттер, стильдер мен мұқаба.
- `qa_check.py` — оқшау уақытша SQLite дерекқорында орындалатын тексерулер.

Тексеру: `.venv/Scripts/python.exe qa_check.py`.

Мұқаба — кіріктірілген ImageGen арқылы жасалған иллюстрациялық кескін. Тауар деректері курстық жұмыс үшін құрастырылған. Тапсырыс дүкеннің дерекқорында тіркеледі, тауар қоры мен сатып алу тарихы жаңартылады.

Мұқаба файлы — `app/static/hero.png`. ImageGen тапсырмасы:

> One wide 3:2 photographic hero image for a Kazakh pet supplies web shop. Real editorial studio photography, happy small golden retriever with teal collar sitting beside a gray tabby cat on a seamless pale aqua background (#b5ded8), both looking at camera. Include a tennis ball and one deep teal pet bowl on the floor, soft natural shadows, daylight, sophisticated minimal e-commerce campaign. Centered cohesive composition, animals fully visible, no text, no watermarks, no letters, no UI.
