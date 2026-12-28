# Non-Git workspace

## Старт

1. Используй указанный пользователем каталог проекта, не домашний каталог, общий vault или родительский каталог проектов вместо него. Запусти команду из точного корня workspace.
2. Выбери покрытие до первой правки (включая спеку и план):

| Покрытие | Вход | Результат |
|---|---|---|
| workspace | `preflight --workspace "/absolute/project/path" --new task` | baseline всех файлов кроме стандартных кэшей и артефактов (см. `ARTIFACT` в helper) |
| targeted | та же команда с `--scope path/to/file` для каждого существующего или нового файла | baseline только явно перечисленных файлов; подходит для большого, синхронизируемого или чувствительного workspace |

Укажи в `PIPELINE_SKILL_DIR` абсолютный путь к установленной папке скилла, содержащей SKILL.md. Пример: в синхронизируемом проекте нужно изменить один конфиг и создать инструкцию. Команда:

```sh
cd "/absolute/project/path"
python3 -I "$PIPELINE_SKILL_DIR/scripts/pipeline.py" preflight \
  --workspace "$PWD" --new correct-config \
  --scope config/settings.json --scope docs/instructions.md
```

Ожидай `OK mode=non-git`, `state_dir=`, `coverage=targeted`; workspace ещё не изменён. При полном baseline лимит 10 000 файлов и 256 МиБ; при targeted те же лимиты действуют на объявленные файлы. Symlink в полном режиме хранится как ссылочная метаинформация, в targeted отклоняется. Не правь файлы через symlink, в исключённых путях или за корнем workspace.

## State и resume

- Helper сохраняет state и оригиналы файлов вне workspace, в приватном локальном каталоге `${XDG_STATE_HOME:-$HOME/.local/state}/pipeline/workspaces/<sha256-пути>`. Baseline – в `state_dir/runs/<run_id>/`: оригиналы файлов и manifest SHA-256. Не редактируй их. Сохрани baseline вместе с архивом state; это локальная копия, не полноценный бэкап.
- Сохраняй `mode`, `workspace`, `run_id`, `baseline_sha`, `targets` при обновлении state. Поля `branch`, `worktree`, `base` — `null`. Занятый state не перехватывай.
- Resume: `preflight --workspace "/absolute/project/path"` из того же корня и с тем же `XDG_STATE_HOME`; обнови session. Сохранённый baseline не заменяется текущими файлами.

## Выполнение и проверка

- План и спеку исполнителя можно держать в state_dir. Документы для пользователя сохраняй по правилам проекта; в targeted включи их пути в targets. План → `state.scope`. В targeted используй точные пути, не globs; scope не может выходить за неизменяемый список targets. При необходимости расширения остановись, сохрани исходный baseline и согласуй безопасное продолжение.
- Выполни baseline-проверку и TDD в исходном каталоге по scope; не создавай worktree/коммиты и не допускай параллельных изменений одного файла. Выполни `verify.cmd`, `diff-guard` и ревью на сравнении с оригиналами. Изменённые файлы, включая удаления, перечисляет `diff-guard`.
- Targeted не обнаруживает изменения вне списка. Явно укажи это в отчёте; если нужна полная проверка scope, используй workspace coverage, а не targeted.
- Вместо rebase и Git-публикации повтори проверку и guard; запиши свежий SHA, выполни `diff-guard --expect-sha <verify.diff_sha>`. Только после проверки и ревью зафиксируй done. Отчитайся о workspace, пути baseline, результатах и ограничениях. Не публикуй автоматически результат или резервную копию.
