-- 0146_history_no_score.sql
--
-- D794: историческая проверка без оценки — визит был, а в старом отчёте нет
-- процента (только текст замечаний, таблица без итога, пустая строка с датой,
-- письмо без балла). Она заводится как ФАКТ ВИЗИТА: точка, дата, причина
-- отсутствия балла и ссылка на источник.
--
-- Оценки у такой проверки нет вовсе: `pct` и `grade` пусты (NULL), а не 0 и не
-- «». Читатели оценок (средние, рейтинги, движение, письма) такую строку не
-- берут; число проверок и история визитов — берут. Поэтому признак `no_score`
-- явный, а не «pct is null»: пустая оценка у остальных строк по-прежнему
-- ошибка, и база её не пропускает.
--
-- Существующие проверки не меняются: у всех `no_score = false`.
--
-- Откат безопасен, пока таких проверок нет; с ними — сначала снять их:
--   alter table inspections drop constraint inspections_legacy_score_as_is;
--   (вернуть старое ограничение 0042), drop constraint inspections_no_score_shape,
--   drop column no_score, drop column no_score_reason,
--   alter column pct set not null, alter column grade set not null;

alter table inspections
    alter column pct drop not null,
    alter column grade drop not null,
    add column no_score boolean not null default false,
    add column no_score_reason text
        check (no_score_reason is null or length(btrim(no_score_reason)) between 1 and 300);

alter table inspections
    drop constraint inspections_legacy_score_as_is,
    add constraint inspections_legacy_score_as_is
        check (origin <> 'legacy'
               or (not no_score and reported_pct is not null and pct = reported_pct)
               or no_score),
    -- Форма «без балла»: только историческая, оценка и буква пусты, причина и
    -- источник названы. Всё остальное — оценка на месте.
    add constraint inspections_no_score_shape
        check ((no_score
                and origin = 'legacy'
                and pct is null and grade is null and reported_pct is null
                and no_score_reason is not null
                and source_ref is not null and length(btrim(source_ref)) > 0)
               or (not no_score
                   and pct is not null and grade is not null
                   and no_score_reason is null));

comment on column inspections.no_score is
    'Историческая проверка без оценки (D794): визит был, процента в старом отчёте нет. pct и grade пусты, причина — no_score_reason, источник — source_ref. В средние, рейтинги, движение и письма не входит; в число проверок и историю визитов входит.';
comment on column inspections.no_score_reason is
    'Короткая причина, почему у визита нет оценки (только при no_score): «только текст замечаний», «таблица без итога», «пустая строка с датой».';
