# Маршрутизация по скриншотам LIBERTY-ROUTING

Серые Available sections в Proxy/Block подтверждены пользователем как подсказки.
Рабочие поля Proxy и Block пусты. Остальное по умолчанию идёт через текущий
outbound proxy (London); сервер, пароль и TLS не меняются.

Direct:
- доменные суффиксы ru и xn--p1ai (РФ);
- geosite:category-ru из Loyalsoldier/v2ray-rules-dat;
- 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16,
  224.0.0.0/4, 255.255.255.255/32.

GeoIP ru НЕ используется: на скриншоте это пример в пустом поле, а не правило.
Российский IP сам по себе не означает direct. Суффикс ru и категория определяют
маршрут по домену. Sniff и DNS reverse_mapping помогают восстановить домен из
трафика TUN; если имя определить невозможно, применяются IP-правила и final.
Точные возможности IPIfNonMatch из другого ядра здесь не копируются: отдельного
правила GeoIP в выбранной схеме нет. IPv6-сети direct не добавляются автоматически.

DNS: Cloudflare DoH по 1.1.1.1 через proxy, Google DoH по 8.8.8.8 через direct.
TLS-имена проверяются. Direct-домены разрешаются через Google, остальные —
через Cloudflare. Fake DNS отсутствует. Доступность прямого Google DoH зависит
от сети пользователя. Старые route.rules и dns.rules заменяются этой схемой,
включая прежние блокировки multicast/служебных портов; остальные outbounds
сохраняются. Direct multicast не гарантирует работу обнаружения устройств:
network namespace всё ещё изолирован от локального сетевого сегмента.

## Подготовка и применение

Подготовленный конфиг: .local-stage/routing-preview.json (содержит секреты).
Для обновления seed перед установкой:

```sh
python3 routing/update-geosite.py --output-dir .local-stage/rules
```

Применить из обычного терминала хоста, не через run-vpn:

```sh
sudo bash routing/apply-routing.sh
```

Требуются существующий пользователь sing-box, рабочий sing-box.service,
Python3, curl и util-linux. Скрипт строит конфиг из актуального установленного,
проверяет его, делает резервную копию в /root/mega-vpn-backup и ОДИН РАЗ
перезапускает VPN. При неуспехе пробы восстанавливает прежний конфиг.
Проверка доступности не доказывает правильность всех отдельных маршрутов.
Исходное состояние активности watchdog сохраняется.

## Ежедневные обновления без рестарта VPN

mega-vpn-rules.timer: ежедневно после полуночи, случайная задержка до 30 минут,
Persistent=true — пропущенное обновление выполняется после включения машины.
Установщик включает таймер только после успешной проверки VPN.

Updatеr скачивает geosite.dat и SHA-256 из ОДНОГО релиза Loyalsoldier, сверяет
checksum, извлекает category-ru, компилирует sing-box rule-set и атомарно
заменяет /var/lib/mega-vpn-rules/category-ru.srs. Sing-box автоматически
перечитывает local rule-set. systemctl restart/reload при обновлении не вызывается.
При сетевой ошибке, несовпадении checksum, пустой категории или ошибке
компиляции прежний файл сохраняется. Следующая плановая попытка — на следующий
день; немедленную можно вызвать вручную. Загрузка идёт обычной сетью службы,
недоступность GitHub не приводит к остановке туннеля.

```sh
systemctl list-timers mega-vpn-rules.timer
journalctl -u mega-vpn-rules.service --no-pager -n 20
sudo systemctl start mega-vpn-rules.service
```

Журнал показывает release, SHA-256, число записей и changed=true/false.
Проверено на релизе 202611242204: 1161 запись; yandex.ru совпал,
google.com не совпал. Это примеры, а не гарантия состава будущих релизов.

Источники:
- https://github.com/Loyalsoldier/v2ray-rules-dat
- https://github.com/v2fly/v2ray-core/blob/master/app/router/routercommon/common.proto
- https://sing-box.sagernet.org/configuration/rule-set/#path
