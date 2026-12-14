# Как выложить проект на GitHub

---

## 1. Что попадёт в репозиторий

Должно быть: `app.py`, `config.py`, `core/`, `sql/`, `templates/`, `static/`,
`scripts/`, `tests/`, `docs/`, `README.md`, `requirements.txt`, `.gitignore`.

Не должно быть: `.venv/`, `data/`, `__pycache__/` — это прописано в `.gitignore`.

---

## 2. Первый коммит

```powershell
cd vet-inspections
git init
git add .
git status
git commit -m "feat: система учёта ветеринарных осмотров"
```

В `git status` не должно быть `data/` и `.venv/`.
Проверьте имя и почту:

```powershell
git config --global user.name "Халетов Дамир"
git config --global user.email "your@email.com"
```

---

## 3. Создать репозиторий на GitHub

1. <https://github.com/new>
2. Имя: `vet-inspections`
3. Public или Private (тогда добавьте преподавателя в Settings → Collaborators).
4. **Не ставьте** галочки «Add README», «Add .gitignore» — они уже есть.
5. Create repository.

```powershell
git branch -M main
git remote add origin https://github.com/<логин>/vet-inspections.git
git push -u origin main
```

Вместо пароля GitHub попросит **Personal Access Token**:
Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate,
права `repo`.

Через GitHub CLI:

```powershell
gh auth login
gh repo create vet-inspections --public --source=. --remote=origin --push
```

---

## 4. Проверить

1. README отрендерился, скриншоты видны.
2. Нет папки `data/`.
3. Оба участника есть в Insights → Contributors.
4. Склонируйте репозиторий в другую папку и прогоните:

```powershell
git clone https://github.com/<логин>/vet-inspections.git
cd vet-inspections
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/seed_demo.py
python app.py
```

Если заработало на чистой копии — проект готов к сдаче.

---

## 5. Релиз (по желанию)

```powershell
git tag -a v1.0 -m "Учебный проект: учёт ветосмотров"
git push origin v1.0
```

На GitHub: Releases → Draft a new release → выбрать тег.

---

## 6. Частые проблемы

| Проблема | Решение |
|---|---|
| `src refspec main does not match any` | Сначала `git add .` и `git commit` |
| `remote origin already exists` | `git remote set-url origin <url>` |
| Не принимает пароль | Нужен токен, а не пароль |
| Случайно закоммитили `data/` | `git rm -r --cached data` и коммит |
| GitHub ругается на CRLF | Нормально; можно добавить `.gitattributes` с `* text=auto eol=lf` |

---

## Чек-лист перед сдачей

- [ ] README со скриншотами
- [ ] `docs/` с ТЗ, инструкциями и шпаргалкой
- [ ] `python -m pytest -q` → 34 passed
- [ ] проект запускается на чистой копии
- [ ] `data/` не в репозитории
- [ ] нет паролей и токенов в коде (демо-пароли — учебные, это нормально)
- [ ] оба участника в Contributors
