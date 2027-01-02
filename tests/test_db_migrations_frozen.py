"""Применённая миграция неизменна — и это проверяется здесь, а не на площадке (T299, #258).

ЧТО СЛУЧИЛОСЬ И ПОЧЕМУ ЭТОГО НЕ ЗАМЕТИЛИ. 09.09.2026 сплошная правка
комментариев по всему репозиторию (коммит `9a44a5f`, задача T223) задела
`0007_model_suggestion.sql` — файл, применённый на площадке 06.09. SQL не
поменялся, поменялись три строки комментария, но отпечаток считается по байтам
файла целиком, и он разошёлся. С этого дня накат на площадке отказывал на
седьмой миграции, а значит `0012` и `0013` туда не попали вовсе: код второй
волны там работал, карта синонимов формулировок жила без своей схемы.

Проверка `test_изменённая_задним_числом_миграция_не_проходит_тихо`
(`tests/test_db_migrate.py`) сторожит поведение РАННЕРА на выдуманном файле и
про настоящие миграции репозитория не знает ничего. Поэтому правка прошла
зелёный прогон и всплыла только на накате.

ЧТО СТОРОЖИТ ЭТА ПРОВЕРКА. Отпечаток каждого файла миграции, записанный здесь
явным списком, в формате раннера `sql1:` — по нормализованному SQL, без
комментариев и лишних пробелов. Правка SQL уже закоммиченного файла красит
прогон сразу, локально, до площадки. Правка КОММЕНТАРИЯ отпечаток не двигает и
прогон не красит — намеренно: база с отпечатками `sql1:` её тоже не замечает.
Новый файл требует строки в списке тем же коммитом.

ОТКУДА ВЗЯТЫ ЗНАЧЕНИЯ. Посчитаны раннером по файлам репозитория. С прежними
сырыми отпечатками (sha256 байтов файла, до D159) они не совпадали ни разу, и
база, восстановленная из дампа старше 21.09.2026, при правке комментария в
применённой миграции накатываться перестанет — эта проверка такого не видит
(#303). Боевая база на VPS — вся на `sql1:` (сверено 14.10.2026: 71 из 71).

ПОЧИНИЛИ КРАСНОЕ — ВОССТАНОВИТЕ ФАЙЛ, А НЕ ПОДГОНИТЕ СТРОКУ. Подогнанный под
правку отпечаток означает ровно то, от чего эта проверка заведена: база, где
миграция применена в другом виде, накатываться перестанет, и узнают об этом на
площадке. Правка применённой миграции всегда идёт НОВЫМ файлом.
"""

from __future__ import annotations

from pathlib import Path

from src.db.migrate import MIGRATIONS_DIR, discover_migrations

#: Имя файла → отпечаток, ТОТ ЖЕ, что раннер пишет в `schema_migrations`:
#: `sql1:<sha256>` по нормализованному SQL — без комментариев и лишних пробелов
#: (`src/db/checksum.py`). Строка добавляется вместе с новым файлом миграции и
#: после этого не меняется никогда. Правка комментария к применённой миграции
#: отпечаток не двигает намеренно: раскатка 17.09.2026 встала именно на ней.
ОТПЕЧАТКИ: dict[str, str] = {
    "0164_walk_oversight.sql": (
        "sql1:893b237f64b1bb87870a14bf47cfc499b95ef2381b2e350c3f8cc677cbfbf5cc"
    ),
    "0161_merged_usage_reads.sql": (
        "sql1:322352bac11205ec3fdf7dee6451c5587d4cc3e5745dc4acd115cfc5c8c7790f"
    ),
    "0160_space_merge.sql": (
        "sql1:bbd4e82b076d91945b71aeef92ecb94f5d52043c126f8cb7802b9e7001c1d937"
    ),
    "0159_calendar_notice_journal.sql": (
        "sql1:b5b125b7eda1e605abf0e5edb2624d747fa4ec5a278dcb8b222f8f2c5d8b1cdd"
    ),
    "0158_technical_requirement_setting.sql": (
        "sql1:c9987dd0d2b85a248d6994a77a9deebd3f998e08c1efad5c883f58814ca0cfbd"
    ),
    "0157_model_usage_provider.sql": (
        "sql1:8dfd4ba17cdf8048e096a122e29bf4491744af6673d4e6ed9318fec5fd7c1dc5"
    ),
    "0156_model_key_pilot_expiry.sql": (
        "sql1:c82f67e92903497758228b931e6b67a5e9cfd26a1d63e4034eb5b16db9c8bdfe"
    ),
    "0155_space_model_keys.sql": (
        "sql1:dcdf619abe7b377ca84112534be1c3538e4ed6af5379b35e75bb6ece88b9966e"
    ),
    "0153_inspection_review_window.sql": (
        "sql1:7006952e78f46341819d263a464ea32090a4866590448cb971447c9cb7e8eb01"
    ),
    "0152_technical_photo_edits.sql": (
        "sql1:7e9a7a14c374460370ced3c9c171a858a667a33bb52a24a02180a384d37b3733"
    ),
    "0139_technical_confirmation_edits.sql": (
        "sql1:90fe08b493b48df9c256fda9de9e3b685973198e0421fba42d04fbf740ae80af"
    ),
    "0138_technical_snapshot.sql": (
        "sql1:4b3b84f7d59b8ee8f65594886bdbdb6a39cd11505ec749ab21741ad07d122752"
    ),
    "0137_report_languages.sql": (
        "sql1:dc4fd45e8d0f8bc13d9dd9deef32484c07bae19e8caac1f8a388febb4f196fef"
    ),
    "0136_inspection_remediation.sql": (
        "sql1:6098a0672d8d7cff5f3c527881c9bc7827ae3a1c9c57704b536315bf400a96ac"
    ),
    "0001_initial_schema.sql": (
        "sql1:c68eb1b448da2143443f5d5145cd75dcd27bd4f0df745599c1514965f39ee335"
    ),
    "0002_unit_directory.sql": (
        "sql1:f7ea4e16c3566e2b8433c852445ebb068337ffc2a234b2ba9ee81de22cda5abb"
    ),
    "0003_tenant_scoped_reads.sql": (
        "sql1:2ccb0b1530b27307ec958d7efa04ca62c23f9519c1c33191ea336d3f18a63e44"
    ),
    "0004_finalized_write_protection.sql": (
        "sql1:cb710fc57551e2bd1dbd5c167877b01a225b44a71974319a096f4d18b64d5094"
    ),
    "0005_reads_by_period.sql": (
        "sql1:636e4f452286d09aa0c8d7633b94401a6800398d3914de20b16569d2ef3a8429"
    ),
    "0006_kind_is_a_code.sql": (
        "sql1:c52b9c1311de0c22ce9355a44413b8f89f3b7586647f48a1a62bce00d219369c"
    ),
    "0007_model_suggestion.sql": (
        "sql1:90a476e42d6f870f843ca216e98d22947f359b251b55304ccb95f7d146afe95f"
    ),
    "0008_auditor_words.sql": (
        "sql1:91a5a2b2aedb812d0a06d01fc0aa0c6567d9e8de930b06c8fba9ff65ebbbf27c"
    ),
    "0009_inspection_info.sql": (
        "sql1:0ef3c2c0c61cb5ab0c2146c0ff859e6ceee71b7d93c57bda7b13ef2f5e09bd8e"
    ),
    "0010_retracted_inspections.sql": (
        "sql1:70eec0e7d8b15c9c1522be0a2da6ceee1b5871f43b6c781a88ce4b346da1a47a"
    ),
    "0011_mcp_personal_access.sql": (
        "sql1:068cd068da465ffb51aa2f084a4fe17568d8e9c92fbd589be7873fcd81be1da6"
    ),
    "0012_phrase_aliases.sql": (
        "sql1:f0f506ba202363aa15e1275ef09920cc9e73ba549e20365d3710e376992a4774"
    ),
    "0013_phrase_alias_curation.sql": (
        "sql1:460369f931ba759ab6af9ea6e16f0d5237214ab3da0be462d419c723b1e2b8c9"
    ),
    # Заведена вместе с файлом (T323) и нигде ещё не применена — это тот
    # единственный момент, когда содержимое миграции можно было менять.
    "0014_web_accounts.sql": (
        "sql1:d48500b536d6fd0bdcc018f5873382a39850ac52042972f2e3c3a8c54c3d84e5"
    ),
    # Заведена вместе с файлом (T325) и нигде ещё не применена.
    "0015_web_login_attempts.sql": (
        "sql1:390bd29a8a3d7bc297f40ef728096cd6a7e44ce81544dc40fe6ebc5254016f18"
    ),
    "0016_web_unlock.sql": (
        "sql1:69d57ebd5297ee7816fa8e600493c0788ab75d2fb59b89a38c8287f3d23af0b3"
    ),
    # География точки (T335) и отчёты проверок (T336). Обе заведены вместе с
    # файлом и на площадке ещё не применены.
    "0017_unit_geography.sql": (
        "sql1:78fcdc69e042819201090307488b7564c8dc7d3f986b2b9c992a315e79f14197"
    ),
    "0018_inspection_reports.sql": (
        "sql1:10226e34e16587df03088ed9f5a7bb95acfb80797edfb99a0ea0aa21c4c1106d"
    ),
    "0019_partner_letters.sql": (
        "sql1:25cc063152855596a3331fd7225d15c1ccee57410cb79ecff6f11070959b046b"
    ),
    "0020_web_user_roles.sql": (
        "sql1:4ba7296245f623f67df1b10d3b788d5ecebe912f846afe2217122e053271d825"
    ),
    "0021_web_user_email.sql": (
        "sql1:5a80704e8d076c55205f62b3b93aee67b7b77ac7bfdc46996917b82cbb5c882b"
    ),
    "0022_web_password_change.sql": (
        "sql1:985220a127c41ea2fd388fc3737670e2acdfbfb82d99e01d8619edb2b635a718"
    ),
    "0023_inspection_checklist_code.sql": (
        "sql1:f4dd0e5a2cc14660e40cd35b99b78448ed0dc0ce6db92e1e25ae139ce3e39f03"
    ),
    "0024_finding_repeat.sql": (
        "sql1:fd334753344578aabe9d4a114f8dfce5081d389f8c9c1bf98a603f91b58e498c"
    ),
    "0025_inspection_moves.sql": (
        "sql1:64b75c8660b7aaab2ceb60c2675cfc32dad983e350ead2330b9e414002de82a4"
    ),
    "0026_photo_previews.sql": (
        "sql1:3372b2fd11d89e9cfc98b0114b3a4b8acab6c2f5bd3af2a0290c7ef5e42deb3b"
    ),
    "0027_tenant_hq.sql": ("sql1:b5cf4026d3470e9c6d3e08a70939ff371febb474238b2b15315444cd490eff75"),
    # Заведена вместе с файлом (Задача 4, D282) и нигде ещё не применена.
    "0028_login_across_spaces.sql": (
        "sql1:507a7b446138c839b21cb94dd5b55cb569a8bc24671ef410929505a2b22192c7"
    ),
    # Заведены вместе с файлами (Задача 5, D283, D284) и нигде ещё не применены.
    "0029_space_countries.sql": (
        "sql1:268227e7e441a600a4013e726f1c0f9886d1c651904f2c3e7e535354c39afac9"
    ),
    "0030_inspection_unit_of_space.sql": (
        "sql1:cfd51bd4a0ba241962fcfbc92d6ef0906b0fed372295fcb7f91873462866527c"
    ),
    # Заведена вместе с файлом (Задача 9, D286) и нигде ещё не применена.
    "0031_bot_bindings.sql": (
        "sql1:78af39fa30505d3950be07b9eaed310efc3098994efe0d2221542da7ddfda5c8"
    ),
    # Заведена вместе с файлом (#324) и нигде ещё не применена.
    "0032_web_own_password.sql": (
        "sql1:f64b46589d9cda89d261da23ed8bc353e50d96e41683b295a14109be328c598f"
    ),
    # Заведена вместе с файлом (ревью безопасности access2) и нигде ещё не применена.
    "0033_definer_search_path.sql": (
        "sql1:1c82c43ad0df14ac507789d39802e980ed4fa89d50aaa2d3eab950a06c37d376"
    ),
    # Этап приёмки (D199). Номера 0032–0033 заняты веткой доступа (#484).
    "0034_inspection_acceptance.sql": (
        "sql1:dddc35114711d27b8665c679b99393924bdede70e20c9fb42913d328c8d0357a"
    ),
    # Заведена вместе с файлом (D303, #411) и нигде ещё не применена.
    "0035_bot_ui_langs.sql": (
        "sql1:6579bf02abc5635cfc8fa8dff1d1ba287b64d09e4ce4d667aa484f90b90450b7"
    ),
    "0036_action_plans.sql": (
        "sql1:3101613414c0dd0562ce5314a5205f58c32d938bb4b99af2fe7e6ed261d6f8da"
    ),
    # Предписания (волна 3, T361). Заведена вместе с файлом, нигде не применена.
    "0037_prescriptions.sql": (
        "sql1:43d57b3c91055a750ab725a703950240dd1bfec580248da175a760d73b6fdd09"
    ),
    # Загрузка исторических проверок через MCP (D305–D310). Заведена вместе с
    # файлом, нигде не применена.
    "0038_inspection_import.sql": (
        "sql1:5e9f5cd90945df496b6f6c9b1e76113ea233543793f6a46d28550c0352dad244"
    ),
    # Рейтинги РС/РКО (схема `ratings`). Заведена вместе с файлом, нигде не применена;
    # до слияния с `main` звалась `0038_ratings.sql` — номер занял `0038_inspection_import`.
    "0039_ratings.sql": ("sql1:b66bcc603c0a28c2eb272a0fc5cf25c0c89438c73aa9594d7671ad2507b0591d"),
    # Роль веб-учётки «контроль» (только HQ). Заведена вместе с файлом, нигде не применена;
    # до слияния с `main` звалась `0039_control_role.sql`.
    "0040_control_role.sql": (
        "sql1:149df9ece74bb0126f1a28a5bf383ffabeb794246d7bb6d2309e69d3f0c811a4"
    ),
    "0041_superadmin.sql": (
        "sql1:47c04207c4e497800c915e85679e06630363fdd0fb703f84eaf198fb681cbeec"
    ),
    # Два режима загрузки: текущая (import) и историческая (legacy), D332/D334.
    # На проде применена (сверено 12.10.2026).
    "0042_import_modes.sql": (
        "sql1:62a7dcd535fddeab514a696d0a7b3a82438d9abb1b195f5d1c669741f4d1ab30"
    ),
    # 0043–0048 вписаны 12.10.2026 по `schema_migrations` прода: отпечатки там
    # совпали с файлами.
    "0043_ratings_layout.sql": (
        "sql1:d3036c7bbeaf2906eb0449bbcffdc885f3583c520951323f5991d531360cf272"
    ),
    "0044_maps.sql": ("sql1:d7145e534c2037ec4843c39e990903eb5a5288fc00c893349fd6607d499d1c8e"),
    "0045_maps_link.sql": ("sql1:18ee3c24a242d496165e5d3b39f6edffce5a781b648d4b646ca05fc33e8cfb74"),
    "0046_unit_profiles.sql": (
        "sql1:62168bcff56597f0ec7b5d4bd45e6fe1ced36fca46cc975f6e3cb613ae0f2d31"
    ),
    "0047_maps_excluded.sql": (
        "sql1:ecf1e1ce3db413ab91245c3c778bc89fb85425316e32192a361b077e6693e39a"
    ),
    "0048_ratings_clusters.sql": (
        "sql1:44054079eab62f6cac0bbaf1edc9676c4d60dcaf5d2c8e354eb4cea3eeed3031"
    ),
    # Сервисные токены внешнего API и журнал обращений (D356, D388). На проде применена
    # (сверено 12.10.2026).
    "0049_api_tokens.sql": (
        "sql1:eee1e66a7944c3b719d87bcb70ca4e10691fcbaf28eb70e10e369f8cbf237ab9"
    ),
    # Оценки в агрегаторах доставки: точки, снимки, журнал сбора (#638, D389).
    # На проде применена (сверено 12.10.2026).
    "0050_aggregators.sql": (
        "sql1:f7ac674be372612e8cbde59a764f6e7c034ec714a8f326c6f4bac052b610166a"
    ),
    # Реестр пиццерий из публичного API Dodo (D424). Ещё не на проде.
    "0051_units_registry.sql": (
        "sql1:aad883b7a6962860d1a4c371a84fa2f4cf32b61eccb5f7d22304cd097f62e734"
    ),
    # Права сервисного токена по методам API, срок, страны, имя и контакт (D425).
    "0052_api_methods.sql": (
        "sql1:0ea00e7d63ea04edf8f84d033b2cc93e62dc9cd27a088e7496f465a8c17e2b4a"
    ),
    # Заявка на обновление оценок агрегаторов вне расписания (D420). Заведена вместе с
    # файлом, нигде не применена.
    "0053_agg_requests.sql": (
        "sql1:eb20618d3e3a042249c7ab91fa77189fea6c682165ab830a08f8a5a9fb793736"
    ),
    # Подключение Claude входом через сайт: OAuth-клиенты, коды, подключения, токены
    # (D417). Заведена вместе с файлом, нигде не применена.
    "0054_oauth.sql": ("sql1:1910114dc4c8aba29afa99f652507743300bd48d381b45b16723c282e4fca2a8"),
    # Индекс под «последнюю оценку на карте» и «оценку пиццерии на дату».
    "0055_maps_ratings_index.sql": (
        "sql1:501361f432c626368e2244b6b4f02715281a15ad7fb644651144bba27b9c5dbe"
    ),
    # Режим «Завершить» в мини-аппе за Telegram ID (D449). Ещё не на проде.
    "0056_finish_modes.sql": (
        "sql1:2d8ac7a95ee79af6f7f11955dc70dcf92d06539d4839936c9db82f0c480cd8cc"
    ),
    # Язык чек-листа, выбранный на старте проверки, за Telegram ID (D451). Ещё не на проде.
    "0057_checklist_langs.sql": (
        "sql1:ce70bb09dfbf79c53076dad9b0d5f4de5f41bdd738cf49125c335087da4f9603"
    ),
    # Перевод комментариев на язык отчёта, выбор аудитора, за Telegram ID (D443). Не на проде.
    "0058_translate_modes.sql": (
        "sql1:2d25456431e1a5ba485bda6ccfd66f8b1d6332faeb40f71515113007a585129f"
    ),
    # Личный токен MCP на учётку сайта со сроком, круг доступа снят (аудит 12.10,
    # D448). Ещё не на проде.
    "0059_mcp_token_identity.sql": (
        "sql1:4635b4dcd913fa4c8ad528f8831ff2d972c44d7e80f9c9f889793db1d08538f1"
    ),
    # Роли УК по D440: бизнес-девелопер и гость; аудиторы УК → девелоперы.
    "0060_d440_roles.sql": (
        "sql1:cb9c791e7ceaa33e5e237dc7024d3901e4ac1ce4fe802904e0594c12cd763552"
    ),
    # «Настройки» (D447): своя почта Google и язык сайта в профиле. Ещё не на проде.
    "0061_web_own_google_lang.sql": (
        "sql1:2cf41cb5512e4a2ceff7b42d3fc5c9ea78a4d381263805e8aacf4d731c444df6"
    ),
    # Изоляция пространств в базе (аудит 12.10, F-037, F-005). Ещё не на проде.
    "0062_space_isolation.sql": (
        "sql1:6914454f0f5520b392b18aa0fd07beb05925abff1e68271bf8c31681693427d9"
    ),
    # «Заморозить» и «Выйти везде» (D462): disabled_by, триггер заморозки, функция выхода.
    "0063_freeze.sql": ("sql1:da101ad0687e59f4913894ca003d4fe35fe15b1646b19d4eaffdf260406f75c2"),
    # «База рейтингов» контроля как источник РС и РКО (D464). Ещё не на проде.
    "0064_ratings_sheet.sql": (
        "sql1:f5ff00cc48e5d61000d6cbb37e038c293f383656e540ab4d011fdafa2daf8314"
    ),
    # Имя и фото из Google в учётке, меню учётки (D468).
    "0065_web_own_google_profile.sql": (
        "sql1:ccc4b514078a965296e77a0d44443ef77c3f1a6ad1af2e3be8c43b92f62961b8"
    ),
    # Перенос проверки с экшн-планом в другую страну отвергается (GHSA-wqh3).
    "0066_move_with_action_plan.sql": (
        "sql1:22d3601fa97db019e08aff3e80219293791a0d2451bcbd7cf304f21e18fd4ca5"
    ),
    # Журнал входов и журнал действий админов (D462, шаг 2).
    "0067_journals.sql": ("sql1:4bd23f1e6ce862a7771df95a021c89adf923e3a9516fdb742714fb3bdd5173ee"),
    # Вторая ступень входа: ключи доступа, приложение, резервные коды (D463).
    "0068_second_factor.sql": (
        "sql1:fd72b43a4886143404ebdaaabf21ce091b581e1db848238ab4bcbafc7479b998"
    ),
    # Ключ доступа как способ входа: вызов без учётки, способ `passkey` в журнале (D485).
    "0069_passkey_login.sql": (
        "sql1:6e90e207a16d3ce7378a331741fd8fda315f07e022a1ff3f9c76575ed92b9992"
    ),
    # Ключ модели в базе, зашифрованный: схема `vault` (D491).
    "0070_model_key.sql": ("sql1:bba15fddbb72adb1f90c42806a5ca13ff4dd634e849a6376b0f310c6e923f9d5"),
    "0071_finding_reading.sql": (
        "sql1:6040348c50fc85957e9e965779180450f84b444530b79360147766727df997ca"
    ),
    # Четыре кластера стран: CEE, Турция, Кавказ, остальные (D502).
    "0072_ratings_clusters_four.sql": (
        "sql1:1f898bf5cbfae6c81ab3574289d6ccab81c07afb81cb24e9ce076eb31f5fa941"
    ),
    # Разбивка проверки по процессам (блокам методики) рядом с зонами (D507, D509).
    "0073_inspection_by_process.sql": (
        "sql1:49ab90c0c335124e40ab42b874e92db527bcb2ff126e19d431ae37620e87b6dc"
    ),
    # Поездки «Календаря», строго своего пространства (D505, D506).
    "0074_trips.sql": ("sql1:fd024426495e15fd8c0e9d94d16a2892c7584c107be94c988a5eb393c92c71bf"),
    # Почта уникальна только среди живых учёток (аудит 12.10, F-031).
    "0075_email_unique_live.sql": (
        "sql1:845d35a99171ce01bdbbb39d5895ebfdc65dcd30b793dd99d0a98b796600fa35"
    ),
    # Номер аккаунта Google за учёткой (аудит 12.10, F-027).
    "0076_google_sub.sql": (
        "sql1:a75768f446388cdf4ab6310bbd6dcbeb2e1fd920b93f05e6c09f9f050a278496"
    ),
    # Постоянный отбор стран у человека, экран «Страны» (D536).
    "0077_web_country_filter.sql": (
        "sql1:fde8cbaea36129227f95f3970ebd93f514c78712af89f73c1130b236c4d8d5e1"
    ),
    "0078_model_usage.sql": (
        "sql1:2db20495ce5444622a4302605e186948b5dc14d47f71517eac3c960f535d7489"
    ),
    # Снятая точка справочника: дубль под другим написанием (D538).
    "0079_units_merged_into.sql": (
        "sql1:2bc2bc88926c72f61a50ce128343ef47f2fa1b189eab2f207ce67262874507f0"
    ),
    # Блок «Сравнение девелоперов и стран» на «Рейтингах» (D551).
    "0080_ratings_layout_compare.sql": (
        "sql1:951eff64e908b971fe164528a9211c467b320c26fdd0f7cec179fb7320de29f6"
    ),
    # Журнал правок записей проверки на приёмке (аудит F-134, #1006).
    "0081_inspection_edits.sql": (
        "sql1:2e0815cb0cb23039e3cd740716238831bd50f0b8303fcc404e25775604480a86"
    ),
    # Общее скользящее окно частоты запросов (аудит F-110, #1006).
    "0082_rate_windows.sql": (
        "sql1:818dd3c0d9cad281b5a7fc2f51ee3c2d400eb7fb4afddc0ce919042e2612437c"
    ),
    # Агрегаторы на «Рейтингах» — своя плитка (D585).
    "0083_ratings_layout_aggregators.sql": (
        "sql1:e2d0b77a7e573dab4eddd5e93b79d4ebd6228000453bf15efb5f0ee49014cef5"
    ),
    # Ключи сервисов на экране «Подключения» (D576, #906).
    "0084_service_keys.sql": (
        "sql1:df6cded467f4d94f01692e50159ea892a7372443ba773990d77e9c9c9e79e023"
    ),
    "0085_learning.sql": ("sql1:6c146c641b714be48e4b9add20e02a91c9a16d80bfdb2b612e928df714fdd513"),
    "0086_osb_role.sql": ("sql1:6159c0ec1b79de8ae59658595c9b603bafed8d64356d15e895afaaad089daa20"),
    "0087_prescription_review.sql": (
        "sql1:f59b34956664e455d45ef7bd272a2b174d14937b3272f67019b63122bb750818"
    ),
    "0088_country_contracts.sql": (
        "sql1:c59b9f1d4557fe6f1371c45b8cce9fd4297ec144a366aaaa1036287d75f942ad"
    ),
    "0089_inspection_edits_delete.sql": (
        "sql1:7c2ae6265e83c8199a184fa57f6a24117fdf890e5fe72136726e63a6fc600832"
    ),
    "0090_notifications.sql": (
        "sql1:357e051c02e5e7f802f351cd0e435481429ab76de8346aaa42ab37c0b125b41e"
    ),
    "0091_units_merge_guard_search_path.sql": (
        "sql1:a08b706eb0cb3db93802ef37ce454b9435f7065b5db4a7ccec3a82b5e9072e73"
    ),
    "0092_action_plan_rows.sql": (
        "sql1:13f5b4a3d8fdde7590a2c7553eec4ec44cf55223081ab1e67a47a4d3d61a73bb"
    ),
    "0093_ratings_rko_service_marks.sql": (
        "sql1:e0aa4a893c3599ba955ee18f8a800690b381ec99b4a0b4a3234e74abf3461aca"
    ),
    "0094_action_plan_file_parsed.sql": (
        "sql1:dde5200038f79dfed7bdf9c0c15163290c1438fca0c8613167fcfe8451f2b3de"
    ),
    "0095_health_checks.sql": (
        "sql1:3b27eb4f6e9255769b1280fabe5f957de31458094c077f72f56a096b8452b49c"
    ),
    "0096_dodois_logins.sql": (
        "sql1:cb16d019ed5aea37f8ec462513c60a9638ada2d0882fecdd76cc527cf50a9513"
    ),
    "0097_dodois_invite_result.sql": (
        "sql1:df01e91ada74526e2c0ae4fd73c28d7df3b05d177dd554e75cf54d54a3523837"
    ),
    "0098_country_report_langs.sql": (
        "sql1:16d066f57e15bba125dd079592ddbd6cd778e89e10d746a75f1028a0d4a9636d"
    ),
    "0099_health_alerts.sql": (
        "sql1:08ebd8b5bc08a214fd2c0bd6c289976f4889967a577ed3c7750b267ba7192de6"
    ),
    "0100_web_user_name_latin.sql": (
        "sql1:09fa3c3acfb53332b19cb2f270ea1c9d7c0808a1951918710e6052f8d03a226b"
    ),
    # Блок «Оценки клиентов» в компоновке «Рейтингов» (D658).
    "0101_ratings_layout_clients.sql": (
        "sql1:9764e2b874a66efb0cee4fd359f62e70006b4df4cb7b13ce3a834d02d5e4486e"
    ),
    # Порядок блоков «Рейтингов» по ярусам D658 на свежей базе (демо).
    "0102_ratings_layout_d658_order.sql": (
        "sql1:fe8730cc5d55c79627558de595033d23ba22582ea55f2bdb3415fdaccf4c9dc0"
    ),
    # Списки копий раздела «Письма и уведомления» (D667, #1130).
    "0103_mailing_cc.sql": (
        "sql1:e05ad23f1a6e5a1782234dab382d94723e08a15cf572c8f415fd02f6136b5e2f"
    ),
    # Шаблоны писем УК с историей версий (#977, #1130).
    "0104_mailing_templates.sql": (
        "sql1:c747faee9a34af432bcf33d725768e163a7e7ebf3f4adc4dc3b0261f681134f1"
    ),
    # Данные Dodo IS для «Качества» по пиццериям и месяцам (D671).
    "0105_dodois_metrics.sql": (
        "sql1:cdf25476ee516f5fa7b24796aacebb02894bbc27a8a693b7dbafcef3e1318527"
    ),
    "0106_inspection_timing.sql": (
        "sql1:161419b558e2d7c1ad051abfc861d2c6942a6a6ab1b55108926d9ff24b0000a0"
    ),
    "0107_inspection_info_photo_answers.sql": (
        "sql1:99f5e802243cc7cf6f7ff3aef97b89e30b4da6a346776833752eccbf588c34ab"
    ),
    "0108_finding_split_history.sql": (
        "sql1:fae2c3f06273b3dc9ff227c62a12decef0eea32430c36769465d7bc91489e012"
    ),
    "0109_service_settings.sql": (
        "sql1:d17b20f0be54e2d3229ffedabbced9c347c2fec4454c334bdad061e495a80667"
    ),
    "0110_country_contacts.sql": (
        "sql1:18188a20e60fdfdfb1897d8164101d50f2e8c6b7cedc73385be8b45b54284a28"
    ),
    "0111_measurement_sets.sql": (
        "sql1:a226e654b55f0087ea05900198beedf45967775b184f06aeccd0bcf1ab4488f7"
    ),
    "0112_country_mailing_recipients.sql": (
        "sql1:0d8c010f7d726aa8bbfd8342464f2a2196c54d7d7b5ba67364156077f3d96af0"
    ),
    "0113_mailing_content_templates.sql": (
        "sql1:adb5ddce7680d4ca5768024926a9a7d38af8efa69ba16b1c0936b6940a62586d"
    ),
    "0114_service_key_health_lock.sql": (
        "sql1:53ddbbbda989ae8b3b974d500618b4f3a110961d4341217566ee092b94ed7c29"
    ),
    "0115_prescription_findings.sql": (
        "sql1:4f46b9430c9dea057f9760feab3ed2997596ed55640e09eb4bbb8eff93fdc7ea"
    ),
    "0116_drop_country_mailing_recipients.sql": (
        "sql1:cfb870117c2fd66754d182a5cdb052a54ec5577b05c343fe900ba1ebdcad8bdf"
    ),
    "0117_drop_country_contracts.sql": (
        "sql1:197243a8eb6e91066460d104bbe7dd59ffb819a1b8bf20b56c6d517d997b0273"
    ),
    "0118_agg_unit_absent_point_links.sql": (
        "sql1:22a43c5c1ccc7c42d66fcec2932a622fbf7b5e76c172600d9d1c509118f3b1b2"
    ),
    "0119_walk_log.sql": ("sql1:8f676694c2cdfa6e8b8d291932a4086a2405e858fd4ad3c4e21d4ff607b7f26f"),
    "0120_walk_log_retention_30d.sql": (
        "sql1:6450da72fa6374d2931de3d8674186f77aaaebc21658072c5996184c57f99162"
    ),
    "0121_api_sales_scope.sql": (
        "sql1:ab25c8457fc6bf0b205b21fd8be0d5d77addb9d0a2768e82c3a57a1905a5cd11"
    ),
    "0122_session_acting_tenant.sql": (
        "sql1:a026727e3bab567db044327a21e4e6ea113124532612bd276dc2a2f5e20cec46"
    ),
    "0123_session_peeks_table.sql": (
        "sql1:0e0a20cf8ba9c222521f9a9675c44a362fe89a2baaf30a4ba06a5d9fa2a49f08"
    ),
    "0124_service_settings_home_attention.sql": (
        "sql1:516582fff5e4a03043e1db26629e4755a14f075928d829037df9cadf02281e7a"
    ),
    "0125_dodois_invite_contour.sql": (
        "sql1:60ae49162704a3bd3931527bcb2d5f0eaff653b3abc3d5e3300666d58c18079a"
    ),
    "0126_dodois_logins_delete.sql": (
        "sql1:a6d0cf78ab501b8c7af9f32c1a9ee5a4470e79a0de1ad3b9779f8bd4e617b022"
    ),
    "0127_maps_reviews.sql": (
        "sql1:77bd784a41f9835064ac40d1a30b9488c6a47b418cb6d1fd8bc9761f39656cc8"
    ),
    "0128_batch_letters.sql": (
        "sql1:d8e2926e741728d76d33ea8e7526a8e2efc7fcf587842738e858b09d45b40cbb"
    ),
    "0129_calendar_deadline.sql": (
        "sql1:179028d9e1baa19cc38edf49dc5b1809681fee1ec39f44532ce745be6bae27df"
    ),
    "0130_close_invariants.sql": (
        "sql1:258cb8af059d226d9ff728d73340f51b1c176611f23d1a4df0243ce66e566a8f"
    ),
    "0131_mailing_templates_lang.sql": (
        "sql1:bb4a88d5b22fcc5866ed2391b30901db79e2a5b4f812e457adae222246a7353d"
    ),
    "0132_photo_backfill_fairness.sql": (
        "sql1:bdb184a14e907b91354942a0c55381e4b17ee82237d362c94abd2afd07461392"
    ),
    "0133_user_deletion.sql": (
        "sql1:b97f1509f6308cb51af4f0f38555828f644de08566c0b1a472cf5156eb2cb760"
    ),
    "0134_inspection_followup.sql": (
        "sql1:9af99a8316fd99336d8409a73b9571cf7685e5bd9dfda22d3550dc42e76b8608"
    ),
    "0135_performance.sql": (
        "sql1:6c9bcea101826179185faa1ef5f0634c2cbf875de2cc055ea23e7da2f60ae137"
    ),
    "0140_partner_space_safety.sql": (
        "sql1:e232cc8f1179839da7406c5c06aa93cd09cd8b3959c87daafb6c7a33d1492924"
    ),
    "0141_space_limits.sql": (
        "sql1:debf9ce865b3c244311e8276e01e742cad7fa4ef2cef76ff496e4e7312a67d86"
    ),
    "0142_web_onboarding.sql": (
        "sql1:277ce90a69b55aef04b44b7389254c4241716dd6fb2cd976c1a04dba12dad844"
    ),
    "0143_feedback.sql": ("sql1:3056ada2d995412ac8b7c60bb781dd65d8ce4c24c1165c9b5663296932432977"),
    "0145_moldova.sql": ("sql1:ad2c16e7a2653432b914731b6c763673e691150a00dd77ca9753a3f981fbafb9"),
    "0146_history_no_score.sql": (
        "sql1:96c3c4b243af90d76c6c29a81878199792ae57c6a0e096b372b741f8ed411f7f"
    ),
    "0147_technical_review_freeze.sql": (
        "sql1:2e4813495166f18ed9298bc88464b30d32fdf03d4657deb3dd7947e9c5401f7c"
    ),
    "0148_quality_sources.sql": (
        "sql1:c8b3b098759dd7d8fac05461a53749b06945ba0dac90040d3916795a7fb45d1d"
    ),
    "0150_product_updates.sql": (
        "sql1:f0fcfae09971e6514e4c520172f47975fbccce44d143bb8eddabe840d4973146"
    ),
    "0151_technical_photos.sql": (
        "sql1:4a64ba56c4de790820de345033ac50fe39135de2b87a1bf7a7e6b5338885457a"
    ),
    "0154_ratings_clusters_six.sql": (
        "sql1:f723b7ed9aa3065d394472651ed3725bf1a4faa749ffc7e5d1f1fa7dc5395e17"
    ),
    "0162_oauth_purge_client_retention.sql": (
        "sql1:62da04f4cb950890e9459c3d5667e61f804f5e8c1d167a629c1583b2d649b104"
    ),
    "0163_model_connections.sql": (
        "sql1:3f413b01994ee4d51920a4b1cc35bb69b7812bd6e95b8367f8efd4ee21a65b1a"
    ),
}


def _отпечатки_файлов() -> dict[str, str]:
    """Отпечатки миграций так, как их считает сам раннер.

    Считаются не своей копией `hashlib`, а `discover_migrations`: важен ровно
    тот отпечаток, который попадёт в `schema_migrations`. Сменится способ
    подсчёта — эта проверка покраснеет, и это правильно: смена способа
    обесценивает отпечатки во всех уже накатанных базах разом.
    """
    return {м.filename: м.checksum for м in discover_migrations()}


def test_закоммиченная_миграция_не_меняется() -> None:
    расхождения = {
        имя: (ожидался, стало)
        for имя, стало in _отпечатки_файлов().items()
        if (ожидался := ОТПЕЧАТКИ.get(имя)) is not None and ожидался != стало
    }
    assert not расхождения, (
        f"содержимое уже закоммиченных миграций изменилось: {sorted(расхождения)}. "
        f"Накат на базе, где они применены, теперь откажет — так встал накат на "
        f"площадке 09.09.2026 (T299). Верните файл к прежнему виду, а правку "
        f"оформите НОВЫМ файлом миграции; подгонять отпечаток в списке нельзя"
    )


def test_каждый_файл_миграции_записан_в_список() -> None:
    """Новый файл — новая строка в списке, тем же коммитом.

    Без этой половины список молча перестаёт покрывать свежие миграции:
    отпечатка нет, сравнивать не с чем, и проверка выше зелёная на файле, за
    которым никто не следит.
    """
    на_диске = set(_отпечатки_файлов())
    в_списке = set(ОТПЕЧАТКИ)
    assert на_диске == в_списке, (
        f"список отпечатков разошёлся с каталогом {MIGRATIONS_DIR.name}: нет строки для "
        f"{sorted(на_диске - в_списке)}, лишние строки для {sorted(в_списке - на_диске)}. "
        f"Новая миграция записывается в список тем же коммитом, которым появилась"
    )


def test_отпечатки_считаются_по_файлам_каталога_миграций() -> None:
    """Список не должен оказаться пересказом самого себя.

    Обе проверки выше сравнивают словарь со словарём, и если бы источником
    второго был не каталог, а тот же список, они проходили бы всегда. Здесь
    подтверждается, что файлы действительно читаются с диска.
    """
    файлы = {путь.name for путь in Path(MIGRATIONS_DIR).glob("*.sql")}
    assert файлы == set(ОТПЕЧАТКИ)
