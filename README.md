# Japan Horizon

Автомобильная песочница на Rust. Цель проекта — свободная езда по дорогам Японии в масштабе 1:1, короткие гонки на любимых маршрутах и возможность играть офлайн на Android.

![Тестовая улица и купе на AYN Thor, версия 0.0](docs/thor.png)

**0.0 · Проверка движка.** На зацикленной улице можно разгоняться, тормозить и перестраиваться. Кадр выше снят на AYN Thor. Улица вымышленная, все объекты строятся из геометрии в коде. Движение пока упрощено. Следующий тест — восьмёрка с мостом и первая физическая модель автомобиля.

[Концепция](CONCEPT.md) · [Архитектура](ARCHITECTURE.md) · [План версий](PLAN.md) · [Правила работы](AGENTS.md)

## Как ехать

| Действие | Клавиатура | Геймпад | Сенсорный экран |
| --- | --- | --- | --- |
| Руль | A / D или ← / → | Левый стик | Водить пальцем по левой половине |
| Газ | W или ↑ | RT | Удерживать справа внизу |
| Тормоз | S, ↓ или пробел | LT | Удерживать справа вверху |
| Сброс | R | Start на Android | — |

На компьютере Esc закрывает окно. На Android также работают кнопки A и B для газа и тормоза. Полоски внизу слева показывают педали. Вверху справа видны частота кадров, среднее время кадра и **IN** — время от получения последнего изменения ввода клиентом до шага модели. Полная задержка от нажатия до вывода на экран будет больше.

## Сборка

Команды выполняются из корня репозитория. Нужны Rust 1.99 или новее и Cargo. Зависимости зафиксированы в Cargo.lock. Скрипты кладут готовые файлы в `dist/`.

### macOS · Apple Silicon

Установите Xcode Command Line Tools. Для запуска во время разработки достаточно `cargo run --locked --bin japan-horizon`. Для сборки ARM64 с локальной подписью выполните

```sh
rustup target add aarch64-apple-darwin
./scripts/macos.sh
open "dist/Japan Horizon.app"
```

### Android · универсальный APK

Для запуска нужны Android 8 или новее и Vulkan 1.1. Для сборки на macOS или Linux x86-64 нужны JDK с keytool, zip и Android SDK. Задайте ANDROID_HOME, добавьте в PATH sdkmanager и adb. Если NDK лежит отдельно, задайте ANDROID_NDK_HOME.

```sh
sdkmanager "platforms;android-36" "build-tools;36.0.0" "ndk;28.2.13676358" "platform-tools"
rustup target add aarch64-linux-android armv7-linux-androideabi i686-linux-android x86_64-linux-android
./scripts/android.sh
adb install -r dist/japan-horizon-0.0.0-universal.apk
adb shell am start -W -n org.japanhorizon.engine/android.app.NativeActivity
```

Один APK содержит arm64-v8a, armeabi-v7a, x86 и x86_64. Скрипт проверяет подпись и выравнивание. Тестовый ключ создаётся в `.tools/android-dev.keystore` с общеизвестным паролем. Для обновления установленной сборки сохраните ключ локально. Для публичных релизов понадобится отдельная подпись.

### Windows · x64

Для сборки на Windows нужны Visual Studio Build Tools с компонентами C++ для настольных приложений, Windows SDK и Rust MSVC. В PowerShell выполните

```powershell
rustup target add x86_64-pc-windows-msvc
.\scripts\windows.ps1
.\dist\japan-horizon.exe
```

На момент первого коммита проверена кросс-компиляция x64 с GNU LLVM. Сборку MSVC и запуск на Windows ещё предстоит проверить.

## Что где находится

- [apps/client](apps/client/src) обрабатывает события окна и ввода, запускает шаги модели и передаёт состояние в рендерер. На компьютере используется winit, на Android — NativeActivity.
- [crates/model](crates/model/src) нормализует оси и обновляет временную модель движения с шагом 1/120 секунды.
- [crates/presentation](crates/presentation/src) рисует через wgpu. Геометрия улицы загружается один раз, три её копии используют один буфер вершин. Камера, приборы и шейдеры находятся здесь же.

## Проверка изменений

```sh
cargo fmt --all --check
cargo test --workspace --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
```

На устройстве нажмите по очереди каждый курок и оба вместе. Проверьте независимость полосок, нейтральное положение стика и сброс газа при сворачивании. Затем вернитесь в игру и проверьте, что кадры снова обновляются.

## Авторство

© 2026 [Delete228](https://github.com/Delete228). Код распространяется под [GPL-3.0-only](LICENSE). См. [AUTHORS](AUTHORS). Сторонние зависимости сохраняют собственные лицензии. Картографические данные в репозиторий не входят.
