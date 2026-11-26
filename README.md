# Mega VPN

Hysteria2 через sing-box для отдельных Linux-приложений. `run-vpn` запускает
приложение в namespace `hy2-vpn`; обычные приложения остаются в сети хоста.
Watchdog по умолчанию только наблюдает. Пользовательские правила разделяют
трафик на Direct, Proxy и Block. Клиент использует выпуск баз Loyalsoldier, закреплённый для London.

## Структура

```text
lib/          запуск приложений, namespace, диагностика и watchdog
scripts/      установка и переключение сохранённых профилей
systemd/      службы и таймер обновления
config/       пример sing-box и редактируемые списки rules/*.txt
routing/      чтение правил, сборка баз и применение маршрутизации
tests/        проверки без изменения сети
docs/         детали маршрутизации и watchdog
hooks/        пустые совместимые замены старых restart-хуков
.local-stage/ локальные профили, базы и архив; исключён из Git
```

## Требования

Linux с systemd, Bash, Python 3, iproute2, curl, util-linux (`flock`, `timeout`
из coreutils), OpenSSL для подготовки сертификатов при необходимости.
Нужен sing-box **1.14.4 или совместимый** с Hysteria2 и TUN. Проверено на 1.14.4;
новые несовместимые версии нужно проверять отдельно. Путь исполняемого файла
в прилагаемой службе — `/usr/bin/sing-box`.

Установка sing-box зависит от дистрибутива: используйте официальный пакет
https://sing-box.sagernet.org/installation/package-manager/ .
Этот репозиторий устанавливает клиентскую обвязку, не VPN-сервер.
Профиль сервера, пароль и сертификат нужно предоставить самостоятельно.

## Установка на новом компьютере

Выполнять из терминала хоста, не через `run-vpn`. Установщик не запускает VPN.

```sh
cd /path/to/Mega_vpn
sudo bash scripts/install-services.sh
```

Установщик создаёт пользователя sing-box при необходимости, ставит копии в
`/usr/local/lib/mega-vpn`, команды в `/usr/local/bin` и unit-файлы. Если службы
sing-box ещё нет, устанавливает прилагаемую. Существующий unit sing-box
сохраняется. Старую amnezia-vpn.service нужно заранее остановить/отключить
в удобный момент: установщик откажется конкурировать с ней.

Подготовьте конфиг на основе `config/client.json`: замените
тестовый IP, пароль и TLS-имя настоящими. Для Salamander добавьте `obfs`;
для самоподписанного сертификата укажите доверенный PEM в `tls.certificate`.
Не переносите `insecure=1` без эквивалентной проверки сертификата.
Сохраняйте теги `proxy` и `direct`, имя TUN `neko-tun`, адрес `172.19.0.2/28`
и `auto_route: false`. Пример сам по себе не даёт доступа к VPN.

```sh
sudo install -o root -g sing-box -m 0640 /path/to/your-config.json /etc/sing-box/config.json
sudo sing-box check -c /etc/sing-box/config.json
sudo systemctl enable sing-box.service sing-vpn.service vpn-watchdog.service
sudo systemctl start sing-box.service sing-vpn.service
vpn-ping -c 4
```

`check` проверяет конфигурацию, но не гарантирует успешный запуск и связь.
После успешной проверки можно включить наблюдение:

```sh
sudo systemctl start vpn-watchdog.service
```

В журнале watchdog должна быть строка `mode=observe`.
`sing-vpn: active (exited)` — нормально; sing-box и watchdog — `active (running)`.

## Импорт split для sing-box

В каталоге `config/` есть три файла.

- [client.json](config/client.json) — базовый шаблон sing-box для `run-vpn`. По умолчанию весь трафик идёт через VPN.
- [client-split.json](config/client-split.json) — тот же шаблон со встроенными DNS и правилами London. Для импорта скопируйте его, укажите в копии параметры своего Hysteria2-сервера и откройте копию в клиенте.
- [split.json](config/split.json) — только DNS и маршруты. Этот файл можно передать владельцу другого профиля.

Оба шаблона содержат тестовый адрес, пароль-заглушку и пример TLS-имени.
Если у вас уже есть рабочий профиль с выходами `proxy` и `direct`, примените к нему
правила офлайн. Подставьте пути к своему профилю и к новой приватной копии:

```sh
python3 routing/build-config.py --input /path/to/profile.json --output /path/to/profile-split.json
sing-box check -c /path/to/profile-split.json
```

Конструктор сохраняет входы, выходы и данные подключения из вашего профиля и заменяет DNS и правила маршрутизации.

Для настроенного `run-vpn` команда `sudo bash routing/apply-routing.sh` устанавливает
те же правила как локальные SRS и переводит ежедневный таймер на закреплённый выпуск.
Она кратко перезапускает VPN.

## Правила Direct / Proxy / Block

Редактируйте:

- `config/rules/direct.txt` — прямое подключение;
- `config/rules/proxy.txt` — явные исключения через VPN;
- `config/rules/block.txt` — запрет соединения.

Одна запись на строку; пустые строки и строки с `#` игнорируются:

```text
# Домены с поддоменами
 domain:ru
 domain:рф
# Только конкретное имя
 full:example.org
# Категории Loyalsoldier
 geosite:category-ru
 geosite:roscomnadzor
 geoip:ru
# IPv4 / IPv6 и сети
 192.168.0.0/16
 10.0.0.1
 2001:db8::/32
```

Пробелы по краям допустимы. URL вида `https://.../path` не является доменным
правилом. Неизвестные типы и отсутствующие категории вызывают ошибку, а не
молча игнорируются. Поддержка синтаксиса категории не гарантирует её наличие
в каждом выпуске базы; например `geosite:ru` нужно проверить обновлением.

По умолчанию напрямую идут домены `.ru`, `.рф` и `geosite:category-ru`,
адреса из `geoip:ru` и перечисленные в списке приватные и служебные IPv4-сети. Proxy/Block пусты.
Остальной трафик идёт через текущий профиль proxy.

Сначала проверяются доменные правила в порядке **Block → Proxy → Direct**.
Если домен не совпал, разрешается IP и проверяются IP/GeoIP в том же порядке.
Поэтому явное доменное решение имеет приоритет над GeoIP. Это приближение
схемы IPIfNonMatch. Для TUN домены восстанавливаются через DNS и sniff;
при невозможности определить имя доступны только IP-правила.

Применить отредактированные списки:

```sh
sudo bash routing/apply-routing.sh
```

Скрипт скачает необходимые базы, проверит SHA-256, соберёт шесть наборов
правил, установит их и конфиг, сделает резервную копию конфига и один раз
перезапустит VPN. Если проверка соединения провалится, вернёт предыдущий
конфиг. Установленные файлы списков/баз при этом остаются обновлёнными:
для полного возврата правил верните прежние txt-файлы и примените их снова.
Состояние активности watchdog сохраняется. Команда может занять несколько
минут из-за скачивания баз; этапы выводятся в терминал.

При следующей установке правила берутся из `config/rules/`, поэтому
не редактируйте только установленную копию `/etc/mega-vpn/rules/`.

## Ежедневное обновление

После успешного применения включается `mega-vpn-rules.timer`: ежедневно,
с задержкой до 30 минут; пропущенное обновление выполняется после загрузки.
Он пересобирает установленные списки по версии и SHA-256 из `/etc/mega-vpn/rules/release.json`.
Версию фиксируем вместе с сервером, чтобы клиент не перешёл на следующий выпуск сам.
Локальные rule-set перечитываются sing-box без перезапуска туннеля.
При ошибке скачивания/checksum/компиляции остаются прежние базы.

```sh
systemctl list-timers mega-vpn-rules.timer
journalctl -u mega-vpn-rules.service -n 30 --no-pager
sudo systemctl start mega-vpn-rules.service  # обновить сейчас, без рестарта VPN
```

При изменении правил согласуйте список Direct с блокировкой London. При смене выпуска
сверьте `config/rules/release.json` с SHA-256 обеих баз на сервере. Пересоберите
оба публичных файла и сохраните их вместе с исходными изменениями:

```sh
python3 routing/update-geosite.py --policy-dir config/rules --export-split config/split.json
python3 routing/build-config.py --input config/client.json --output config/client-split.json
sing-box check -c config/client-split.json
```

Клиенты с импортированным автономным профилем получают следующую версию при повторном импорте.

DNS для Direct-доменов — Google DoH напрямую, для остальных — Cloudflare
DoH через VPN. Fake DNS не используется. Прямой DNS может блокироваться
вашей сетью; GeoIP не устраняет ограничения прямого подключения.

## Использование и диагностика

```sh
run-vpn curl https://example.com
run-vpn firefox
vpn-ping -c 4
vpn-ping --watch
journalctl -u sing-box -u sing-vpn -u vpn-watchdog -n 60 --no-pager
```

У браузера нужен отдельный экземпляр/профиль: уже открытый процесс может
принять запрос вне namespace. IPC не изолируется. IPv6 внутри namespace
не настроен по умолчанию. Multicast в Direct не делает namespace частью LAN.

`vpn-ping --fix` — ручное восстановление с лимитами. Это не безусловный
рестарт. Принудительный рестарт обрывает VPN-соединения:

```sh
sudo systemctl restart sing-box.service sing-vpn.service
```

Настройки namespace/режима watchdog: root-owned `/etc/mega-vpn/config`,
Bash-присваивания, без права записи группы и остальных. Не меняйте имя
namespace работающих приложений без запланированной миграции.
Подробности: [watchdog](docs/watchdog.md), [маршрутизация](docs/routing.md).

## Обновление существующей установки

Перемещение файлов репозитория не обновляет установленные копии.
Выполните `sudo bash scripts/install-services.sh`; это не перезапускает VPN.
Watchdog читает новый скрипт после своего следующего запуска. Для перехода
с прежнего единственного category-ru.srs на редактируемые списки выполните
`sudo bash routing/apply-routing.sh` (с кратким обрывом соединений).
Скрипты `scripts/switch-core.sh` и `scripts/switch-london.sh` работают только
при наличии соответствующих приватных профилей в `.local-stage/`.

## Проверки проекта

```sh
python3 tests/test-routing.py
bash tests/test-offline.sh
bash tests/test-watchdog.sh
```

Эти тесты не меняют сеть и не запускают службы. Реальная загрузка баз отдельно:

```sh
python3 routing/update-geosite.py --policy-dir config/rules --output-dir .local-stage/rules
```

Пароли, профили и диагностические архивы не должны попадать в Git.
Старые установщики и выводы расследования сохранены в `.local-stage/archive/`;
исходная версия проекта доступна в истории Git.
