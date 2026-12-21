-- 0154_ratings_clusters_six.sql
--
-- Шесть кластеров стран вместо четырёх (D817), как на главной странице качества:
-- MENA, Турция, Беларусь, Европа (прежний CEE без Беларуси, с Молдовой), Новые страны,
-- Кавказ и Центральная Азия. Ключи CEE, TR, CAUCASUS сохраняются, чтобы прежние адреса
-- «Рейтингов» и сохранённые отборы не потерялись; новые — BY, MENA, NEW. OTHER остаётся
-- местом для новой страны из загрузки справочника, пока её не отнесут к кластеру.
-- Меняет состав D502 (0072). Исходные оценки не затрагиваются.
--
-- Раннер оборачивает файл в одну транзакцию сам.

alter table ratings.countries drop constraint countries_cluster_check;

alter table ratings.countries
    add constraint countries_cluster_check
    check (cluster in ('CEE', 'BY', 'TR', 'CAUCASUS', 'MENA', 'NEW', 'OTHER'));

update ratings.countries set cluster = 'BY' where code = 'BY';
update ratings.countries set cluster = 'CEE' where code = 'MD';
update ratings.countries set cluster = 'MENA' where code in ('AE', 'IQ', 'NG', 'QA');
update ratings.countries set cluster = 'NEW' where code in ('ID', 'MX', 'IN');
update ratings.countries set cluster = 'CAUCASUS' where code in ('KG', 'MN', 'TJ');
