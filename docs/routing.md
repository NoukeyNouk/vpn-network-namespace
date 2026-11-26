# Устройство маршрутизации

Пользовательские списки находятся в config/rules/{block,proxy,direct}.txt.
Синтаксис и установка описаны в [README](../README.md#правила-direct--proxy--block).

policy.py проверяет строки, IDNA-домены и IP/CIDR. update-geosite.py загружает
только нужные geosite.dat/geoip.dat из релиза Loyalsoldier в `config/rules/release.json`,
сверяет SHA-256, извлекает категории и компилирует шесть файлов:
{block,proxy,direct}-{domain,ip}.srs. Пустой список компилируется в пустой набор,
а не в правило, совпадающее со всем трафиком. Неверные категории, повреждённый
protobuf, inverse GeoIP и ошибки компиляции отменяют публикацию.

Режим `--export-split` использует те же разобранные списки и те же проверенные данные.
Он записывает готовые разделы DNS и route со встроенными правилами в один JSON.
Пустые inline-наборы и ссылки на них опускаются. Импорт через `build-config.py`
без `--rules` читает этот файл без доступа к сети.

Все файлы проходят компиляцию до публикации. Замена каждого файла атомарна;
замена всех шести не является единой транзакцией, поэтому при обновлении
возможен краткий промежуток с базами двух версий. До завершения проверки
ничего не публикуется. Пароль VPN и сервер не входят в обновляемые файлы.

build-config.py сохраняет inbounds/outbounds, заменяет dns и route.rules/rule_set.
Порядок: sniff, DNS hijack, доменные Block/Proxy/Direct, resolve, IP Block/Proxy/Direct,
затем proxy по умолчанию. DNS-блокировки применяются только к доменам: GeoIP
проверяется при маршрутизации соединения после получения IP.

Ежедневный updater работает от sing-box, с StateDirectory=mega-vpn-rules и
ProtectSystem=strict. Копии пользовательских списков принадлежат root.
Загрузка выполняется по HTTPS через обычную сеть службы. Нет systemctl
restart/reload в updater. При сетевой ошибке следующая плановая попытка —
на следующий день. Журнал включает release, checksum и имена изменённых файлов.

Источники:
- https://github.com/Loyalsoldier/v2ray-rules-dat
- https://github.com/v2fly/v2ray-core/blob/master/app/router/routercommon/common.proto
- https://sing-box.sagernet.org/configuration/rule-set/#path
