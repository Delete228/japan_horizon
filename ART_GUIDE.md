# Графика Japan Horizon · 0.1.12

[Художественное направление](ART_DIRECTION.md) · [Исследования](docs/art/RESEARCH.md) · [История решений](docs/art/DECISIONS.md)

[Задача агента, приёмы и бюджет памяти](art/AGENTS.md) · [Права на графику](art/CREDITS.md) · [Сборка игры](README.md)

![Улица Electric с игровыми материалами](docs/electric.png)

## Начните с одного окна

1. В своей ветке откройте [окно Electric](art/buildings/electric/window.png). Сделайте раму шире или измените отражение. Для проверки сохраните пробный вариант под другим именем.
2. Откройте `art-viewer.html` из комплекта дизайнера в браузере. Для работы с этим файлом достаточно браузера. Выберите Electric и материал ELECTRIC_WINDOW, примерьте PNG, сравните A/B. Можно открыть GLB кнопкой или перетащить его на сцену. Примерки живут только в этой вкладке.
3. Если всё нравится, сохраните PNG по исходному пути в `art/`. Проверьте результат в игре на ближнем доме и в конце улицы. Мастерская показывает схему квартала, в игре другие перспектива, свет и масштаб. HTML сохраняет снимок исходников на момент создания. После правок его можно собрать заново.
4. В PR добавьте изменённый исходник, кадры до и после и сведения об авторстве. Для передачи в игру достаточно файлов в репозитории. Релизные сборки включают их автоматически.

### Команды из корня репозитория

```sh
cargo run --locked -p jh-art --features authoring -- check
cargo run --locked -p jh-art --features authoring -- view
cargo run --locked -p jh-art --features authoring -- bake
```

`check` проверяет активный комплект. `view` создаёт автономный `target/art-viewer.html`, можно добавить путь к пробному GLB после `view`. `bake` показывает размер сжатого пакета `target/starter.jha`. Обычная сборка сама выполняет упаковку. Тесты `cargo test --locked -p jh-art --features authoring` проверяют также все четыре шаблона и целостность пакета.

### Смотреть изменения в игре

На macOS или Linux запустите из корня проекта

```sh
JH_ART_DIR="$PWD/art" cargo run --locked -p client --features art-dev --bin japan-horizon
```

В Windows PowerShell

```powershell
$env:JH_ART_DIR = (Resolve-Path art).Path
cargo run --locked -p client --features art-dev --bin japan-horizon
```

Сохраните файл. Проверка изменений идёт в фоне примерно каждые 0,6 с. При ошибке остаётся последняя загруженная сцена, диагностика выводится в терминал. Код Rust и WGSL потребует пересборки. На Android установите заново собранный APK. Автоматизированные заезды выполняются отдельно по [правилам отладки](docs/DEBUG.md).

## Материалы и район

Изменения общего материала видны на всех его экземплярах. Стены, покрытие дорог и дерево удобно делать бесшовными, с мягким контрастом. Для тонируемых деталей оставляйте светлую базу, в игре она умножается на цвет поверхности. Окно или вывеску рисуйте целиком от края до края. Вывеска показывается в пропорции 4:1, фасад автомата — 1,44 × 2,06 м. Текущий сборщик помещает каждый рисунок в отдельный слой 256² и генерирует уменьшенные копии. Исходник может быть прямоугольным.

[Electric](art/styles/electric.toml), [Old Town](art/styles/old_town.toml) и [Rural](art/styles/rural.toml) задают шесть оттенков `walls`, пять `accents` в формате #RRGGBB и имена материалов `wall`, `window`, `sign`, `vending`. Поле `sign_every` управляет шагом вывесок (1–1024). Например, Rural использует вывеску и автомат Old Town вместе со своими стенами и окнами.

| Имя материала в GLB или TOML | Редактируемый PNG |
|---|---|
| `ASPHALT` | [materials/asphalt.png](art/materials/asphalt.png) |
| `GRAVEL` | [materials/gravel.png](art/materials/gravel.png) |
| `CONCRETE` | [materials/concrete.png](art/materials/concrete.png) |
| `GLASS` | [materials/glass.png](art/materials/glass.png) |
| `WOOD` | [materials/wood.png](art/materials/wood.png) |
| `ROOF` | [materials/roof.png](art/materials/roof.png) |
| `GRASS` | [materials/grass.png](art/materials/grass.png) |
| `METAL` | [materials/metal.png](art/materials/metal.png) |
| `RUBBER` | [materials/rubber.png](art/materials/rubber.png) |
| `ELECTRIC_WALL` | [buildings/electric/wall.png](art/buildings/electric/wall.png) |
| `ELECTRIC_WINDOW` | [buildings/electric/window.png](art/buildings/electric/window.png) |
| `ELECTRIC_SIGN` | [buildings/electric/sign.png](art/buildings/electric/sign.png) |
| `OLD_WALL` | [buildings/old_town/wall.png](art/buildings/old_town/wall.png) |
| `OLD_WINDOW` | [buildings/old_town/window.png](art/buildings/old_town/window.png) |
| `OLD_SIGN` | [buildings/old_town/sign.png](art/buildings/old_town/sign.png) |
| `RURAL_WALL` | [buildings/rural/wall.png](art/buildings/rural/wall.png) |
| `RURAL_WINDOW` | [buildings/rural/window.png](art/buildings/rural/window.png) |
| `VENDING_ELECTRIC` | [props/vending_machine/electric/front.png](art/props/vending_machine/electric/front.png) |
| `VENDING_OLD` | [props/vending_machine/old_town/front.png](art/props/vending_machine/old_town/front.png) |
| `BARK` | [vegetation/bark.png](art/vegetation/bark.png) |
| `FOLIAGE` | [vegetation/foliage.png](art/vegetation/foliage.png) |
| `PAINT` | [vehicles/paint.png](art/vehicles/paint.png) |
| `MOUNTAINS` | [environment/mountains.png](art/environment/mountains.png) |
| `SIDEWALK` | [materials/sidewalk.png](art/materials/sidewalk.png) |

Текущий импорт поддерживает один кадр PNG 8 бит RGB или полностью непрозрачный RGBA до 2048 × 2048 и 20 МиБ. Новый слот добавляется в [SLOTS](crates/art/src/lib.rs) и в нужную поверхность или стиль. Для отдельного эксперимента `python3 tools/generate_starter_art.py` воспроизводит стартовый набор в `output/`. PNG художника в `art/` остаются на месте.

![Деревянные фасады Old Town](docs/old-town.png)

## Модели из Blender и других редакторов

Экспортируйте статический GLB в метрах с треугольниками и непрозрачными материалами. Сохраните имена из таблицы и первый UV-канал TEXCOORD_0. Цвет материала работает как множитель. Для плоского цвета есть SOLID, для стоп-сигналов кузова — BRAKE_LIGHT. Поддерживаются суффиксы Blender вроде PAINT.001. Изображения берутся из общей библиотеки. Сейчас импорт принимает GLB до 16 МиБ без встроенных картинок, анимации, скелетов, морфов и разреженных данных. Мастерская даёт предварительный просмотр, окончательная проверка проходит в Rust.

**Автомат.** Редактируйте [model.glb](art/props/vending_machine/model.glb). Начало координат по центру нижнего заднего края. Габариты в метрах X ±0,72, Y от 0 до 2,06, Z от 0 до 0,16 в сторону улицы. До 48 треугольников. Лицевая сторона VENDING_ELECTRIC автоматически получает материал района.

**Машины.** Импортируйте `template.glb` из нужной папки. Экспортируйте только кузов рядом как `body.glb`. Чтобы вернуть процедурную модель, переместите свой `body.glb` в папку набросков вне `art/`. Колёса движутся отдельно. Оставляйте зазоры для поворота и хода подвески. В игре проверьте торможение и все камеры. Текущий предел на кузов 32 000 треугольников и ±8 м по каждой оси. Перед автомобиля направлен к −Z, вверх +Y, вправо +X. Начало на земле под центром масс. У колёс радиус 0,31 м и центры X ±0,75 м, Y 0,31 м.

| Шаблон | Z передней оси, м | Z задней оси, м |
|---|---:|---:|
| [B600](art/vehicles/b600/template.glb) | −1,1844 | 1,3356 |
| [Supercar](art/vehicles/supercar/template.glb) | −1,4112 | 1,1088 |
| [SUV](art/vehicles/suv/template.glb) | −1,1340 | 1,3860 |
| [Drift](art/vehicles/drift/template.glb) | −1,3356 | 1,1844 |

Отдельные здания пока собирает [генератор района](crates/presentation/src/mesh/district.rs). Для новых форм, других правил сборки или эффектов можно менять и его, и рендерер. Сверяйте любые изменения формата с игрой, мастерской и тестами.
