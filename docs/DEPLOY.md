# Как выложить сайт в интернет (бесплатно)

В проекте уже всё готово к хостингу: `Procfile`, `render.yaml`, `gunicorn` в зависимостях,
health-check `/healthz`, автоматическое наполнение демо-данными (`AUTO_SEED=1`) и настройка
через переменные окружения (`PORT`, `SECRET_KEY`, `DB_PATH`).

Нужны два бесплатных сервиса: **GitHub** (где лежит код) и один из хостингов ниже.
Карта для бесплатных тарифов не требуется.

---

## Шаг 0. Выложить код на GitHub

Без этого Render не сможет забрать проект. Подробно — в [GITHUB.md](GITHUB.md), коротко:

```powershell
cd "C:\Users\User\Documents\Default Project\vet-inspections"
git branch -M main
git remote add origin https://github.com/<логин>/vet-inspections.git
git push -u origin main
```

Создайте пустой репозиторий `vet-inspections` на <https://github.com/new>.
Вместо пароля GitHub попросит токен (Settings → Developer settings → Personal access tokens → Tokens (classic), права `repo`).

---

## Вариант 1. Render — рекомендую (деплой из GitHub, автообновление)

**Плюсы:** HTTPS сразу, обновление сайта по `git push`, настройка в один клик через `render.yaml`.
**Минусы бесплатного тарифа:** сайт засыпает после 15 минут без посетителей (первый заход
после сна — 30–60 секунд), диск непостоянный: после перезапуска база пересоздаётся.

### Как развернуть

1. Зарегистрируйтесь на <https://render.com> кнопкой **Sign up with GitHub** (бесплатно).
2. **New +** → **Blueprint** → выберите репозиторий `vet-inspections` → **Apply**.
   Render прочитает `render.yaml` и сам настроит:
   - Python 3.12 и `gunicorn`;
   - `AUTO_SEED=1` — при каждом старте пустая база наполняется демо-данными;
   - `SECRET_KEY` — сгенерируется случайно.
3. Подождите 2–3 минуты, пока идёт сборка.
4. Получите ссылку вида `https://vet-inspections.onrender.com` — это и есть ваш сайт.
5. Проверьте: откройте ссылку, войдите `vet / vet123`.

### Если Blueprint не сработал — вручную

**New +** → **Web Service** → выберите репозиторий → заполните:

| Поле | Значение |
|---|---|
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4` |
| Health Check Path | `/healthz` |

Вкладка **Environment** → добавьте переменные:

```
AUTO_SEED = 1
SECRET_KEY = <любая длинная случайная строка>
PYTHON_VERSION = 3.12.7
```

### Как обновлять

```powershell
git add .
git commit -m "что изменил"
git push
```

Render сам увидит новый коммит и пересоберёт сайт (1–2 минуты).

### Что важно знать про бесплатный тариф

- **Засыпание.** Если сайт никто не открывал 15 минут, он «засыпает». Первый заход
  после сна — до минуты. Это нормально; если нужно, чтобы не засыпал, — см. вариант 2.
- **База.** Диск непостоянный, поэтому после перезапуска изменения (новые животные,
  проведённые осмотры) пропадут, а демо-данные восстановятся автоматически.
  Для показа преподавателю этого достаточно. Нужна постоянная база — вариант 2 (PythonAnywhere)
  или платный диск на Render.

---

## Вариант 2. PythonAnywhere — не засыпает, база сохраняется

**Плюсы:** бесплатно навсегда, сайт всегда включён, файл базы `data/app.db` сохраняется.
**Минус:** обновления загружаются вручную (git pull + кнопка Reload).

1. Зарегистрируйтесь на <https://www.pythonanywhere.com> → тариф **Beginner (Free)**.
2. Откройте **Consoles → Bash** и выполните:

```bash
git clone https://github.com/<логин>/vet-inspections.git
cd vet-inspections
mkvirtualenv --python=/usr/bin/python3.12 venv
pip install -r requirements.txt
python scripts/seed_demo.py
```

3. Вкладка **Web** → **Add a new web app** → **Next** → **Manual configuration** → **Python 3.12** → **Next** → **Done**.
4. В разделе **Code** укажите:
   - Source code: `/home/<логин>/vet-inspections`
   - Working directory: `/home/<логин>/vet-inspections`
5. Нажмите ссылку **WSGI configuration file** (файл вида `/var/www/<логин>_pythonanywhere_com_wsgi.py`)
   и замените его содержимое на:

```python
import os
import sys

path = "/home/<логин>/vet-inspections"
if path not in sys.path:
    sys.path.insert(0, path)

os.environ["SECRET_KEY"] = "придумайте-длинную-случайную-строку"
os.environ["AUTO_SEED"] = "1"

from app import app as application
```

6. **Save** → зелёная кнопка **Reload**.
7. Сайт доступен по адресу `https://<логин>.pythonanywhere.com`. Вход: `vet / vet123`.

### Как обновлять

Bash-консоль:

```bash
cd vet-inspections
git pull
```

Затем вкладка **Web** → **Reload**.

---

## Вариант 3. Свой VPS (если захочется полного контроля)

Ubuntu 22.04/24.04, 1 ГБ ОЗУ достаточно:

```bash
sudo apt update && sudo apt install -y python3-venv nginx git
git clone https://github.com/<логин>/vet-inspections.git /opt/vet-inspections
cd /opt/vet-inspections
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
AUTO_SEED=1 python scripts/seed_demo.py
gunicorn app:app --bind 127.0.0.1:8000 --workers 1 --threads 4
```

Дальше — systemd-сервис и nginx с HTTPS (certbot). Для курсовой обычно не нужно:
бесплатных вариантов выше достаточно.

---

## Чек-лист после деплоя

- [ ] Ссылка открывается, видна страница входа
- [ ] Вход `vet / vet123` работает
- [ ] На главной есть животные и просроченные осмотры (значит, `AUTO_SEED` сработал)
- [ ] Открывается отчёт и кнопка «Печать»
- [ ] `https://<адрес>/healthz` возвращает `{"ok": true}`

## Если что-то не так

| Симптом | Причина и решение |
|---|---|
| Первый заход грузится минуту | Render «просыпается» — подождать и обновить страницу |
| `Application error` / 502 | Открыть **Logs** в Render или **Error log** в PythonAnywhere |
| Главная пустая, нет животных | Не сработал `AUTO_SEED`: проверьте переменную окружения или выполните `python scripts/seed_demo.py` |
| После перезапуска пропали изменения | Особенность бесплатного Render (непостоянный диск); для постоянной базы — PythonAnywhere |
| `gunicorn: command not found` | Не установлены зависимости: `pip install -r requirements.txt` |
| PythonAnywhere: `DisallowedHost` | В WSGI-файле убедитесь, что импортируется именно `from app import app as application` |
