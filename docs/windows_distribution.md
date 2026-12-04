# Переносимая Windows-сборка

Пакет `meshBuilder-v0.1.0-windows-x64.zip` предназначен для Windows x64.
Нужно распаковать архив целиком и запустить `meshBuilder/meshBuilder.exe`.
Python и библиотеки входят в `_internal`; удалять эту папку нельзя.
Инструкция пользователя лежит рядом с EXE в `WINDOWS_START.txt`.
STAR-CCM+ устанавливается отдельно.

## Как устроена сборка

PyInstaller создаёт папку с EXE, Python, Qt, NumPy, SciPy, Matplotlib, Shapely,
IAPWS и необходимыми ресурсами. Спецификация сохраняет расположение справки
и Java-шаблонов относительно модулей приложения. Интерпретатор внутри EXE
использует UTF-8, включая пути с кириллицей.

Исходники приложения берутся из выбранного тега релиза отдельным checkout.
Инструменты упаковки берутся из проверяемого коммита workflow. Таким образом,
добавление EXE к существующему v0.1.0 не меняет тег и код приложения этого выпуска.
`BUILD_INFO.json` содержит оба SHA, версию Python и версии зависимостей сборки.
Рядом с ZIP публикуется файл `.zip.sha256` с SHA-256 архива.

## Проверка перед публикацией

Workflow [Windows portable EXE](../.github/workflows/windows-release.yml):

1. Собирает приложение на Windows x64 с Python 3.11.
2. Распаковывает готовый ZIP в другой каталог с пробелами и кириллицей.
3. Убирает внешние Python/Java из PATH, очищает PYTHONPATH/PYTHONHOME и запускает EXE.
4. Проверяет расположение библиотек внутри комплекта, создание GUI, построение
   сетки, диагностику Shapely, свойства воды, сохранение/чтение JSON и экспорт
   Plot3D, setup-макроса и комплекта TDC. Результат записывается в `smoke.json`.
5. Запускает обычный EXE без тестового флага, проверяет главное окно и штатное закрытие.
6. Только после успеха прикладывает ZIP и SHA-256 к релизу.

Это проверка на Windows runner с изолированными путями Python. Полная проверка
на пользовательских версиях Windows и в настоящей STAR-CCM+ остаётся отдельной.

Для существующего релиза: Actions → Windows portable EXE → Run workflow,
ветка `main`, `release_tag=v0.1.0`, `publish=true`. Для проверки без публикации
оставьте `publish=false`. Новые опубликованные релизы запускают сборку автоматически.
Существующие assets не перезаписываются.

## Ручная сборка разработчика

На Windows x64 с Python 3.11 из checkout инструментов упаковки:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r packaging/windows/requirements-build.txt
.\.venv\Scripts\python.exe tools/build_windows.py --source . --output dist --work build
```

Для повторения релизного пакета используйте SHA `packagingCommit` из
`BUILD_INFO.json`, а в `--source` передайте отдельный checkout `applicationCommit`.
Передача `--release-tag v0.1.0` дополнительно проверяет совпадение версии приложения.
Проверку ZIP выполняет `packaging/windows/verify.ps1`.
