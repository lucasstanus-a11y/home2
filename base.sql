-- ════════════════════════════════════════════════════════════════
--  HOME 2 — la base partagée de la régie
--  À coller dans Supabase → SQL Editor → Run. Une seule fois.
-- ════════════════════════════════════════════════════════════════

-- 1. La table : un enregistrement = une ligne, quelle que soit sa nature.
create table if not exists regie (
  id          text primary key,
  collection  text not null,
  donnees     jsonb not null,
  maj         timestamptz not null default now()
);

create index if not exists regie_collection on regie (collection);

-- 2. L'API a le droit de toucher cette table.
--    (sans ça, Supabase refuse tout, même avec les règles ci-dessous)
grant usage on schema public to anon, authenticated;
grant select on table regie to anon, authenticated;
grant insert, update, delete on table regie to authenticated;

-- 3. Qui a le droit de voir quoi.
alter table regie enable row level security;

-- Les collections qui touchent à l'argent. Elles ne sortent de la base que
-- pour Lucas et Oscar. Ce n'est pas un masquage à l'écran : pour tous les
-- autres, connectés ou non, les lignes n'existent pas.
drop policy if exists "lecture du non sensible" on regie;
create policy "lecture du non sensible" on regie
  for select
  to anon
  using (collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'));

-- Les anciennes règles, remplacées par celles d'en dessous.
drop policy if exists "lecture complete" on regie;
drop policy if exists "ecriture des connectes" on regie;
drop policy if exists "lecture" on regie;
drop policy if exists "ajout" on regie;
drop policy if exists "modification" on regie;
drop policy if exists "suppression" on regie;

-- Lire : Lucas et Oscar voient tout. Les autres, tout sauf l'argent.
create policy "lecture" on regie
  for select
  to authenticated
  using (
    (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film')
    or collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires')
  );

-- Écrire : Lucas et Oscar sans limite ; Arthur partout sauf l'argent ;
-- Yann seulement sa propre ligne du calendrier — il ne peut pas toucher
-- aux dates des autres. Xavier n'apparaît pas : il lit, et c'est tout.
create policy "ajout" on regie
  for insert
  to authenticated
  with check (
    (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film')
    or ((auth.jwt() ->> 'email') = 'arthur@home2.film'
        and collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'))
    or ((auth.jwt() ->> 'email') = 'yann@home2.film'
        and collection = 'dispos' and id = 'yann')
  );

create policy "modification" on regie
  for update
  to authenticated
  using (
    (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film')
    or ((auth.jwt() ->> 'email') = 'arthur@home2.film'
        and collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'))
    or ((auth.jwt() ->> 'email') = 'yann@home2.film'
        and collection = 'dispos' and id = 'yann')
  )
  with check (
    (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film')
    or ((auth.jwt() ->> 'email') = 'arthur@home2.film'
        and collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'))
    or ((auth.jwt() ->> 'email') = 'yann@home2.film'
        and collection = 'dispos' and id = 'yann')
  );

create policy "suppression" on regie
  for delete
  to authenticated
  using (
    (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film')
    or ((auth.jwt() ->> 'email') = 'arthur@home2.film'
        and collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'))
    or ((auth.jwt() ->> 'email') = 'yann@home2.film'
        and collection = 'dispos' and id = 'yann')
  );

-- 4. La date de dernière modification, tenue à jour toute seule.
create or replace function regie_touche()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.maj = now();
  return new;
end;
$$;

drop trigger if exists regie_maj on regie;
create trigger regie_maj before update on regie
  for each row execute function regie_touche();

-- 5. Le temps réel : ce qu'Oscar saisit apparaît chez Lucas sans recharger.
alter publication supabase_realtime add table regie;

-- ═══════ 6. Les fichiers ═══════
-- Un seau prive : les documents et les tickets de caisse n'ont rien a
-- faire en acces libre sur Internet. Deux dossiers dedans :
--   partage/ : ce que Lucas envoie a un partenaire (l'invite y accede)
--   interne/ : tout le reste, reserve a ceux qui ont un compte
insert into storage.buckets (id, name, public, file_size_limit)
values ('fichiers', 'fichiers', false, 26214400)
on conflict (id) do update set public = false, file_size_limit = 26214400;

drop policy if exists "fichiers partages" on storage.objects;
drop policy if exists "fichiers lecture" on storage.objects;
drop policy if exists "fichiers depot" on storage.objects;
drop policy if exists "fichiers retrait" on storage.objects;

create policy "fichiers partages" on storage.objects for select to anon
  using (bucket_id = 'fichiers' and (storage.foldername(name))[1] = 'partage');

create policy "fichiers lecture" on storage.objects for select to authenticated
  using (bucket_id = 'fichiers');

create policy "fichiers depot" on storage.objects for insert to authenticated
  with check (bucket_id = 'fichiers'
    and (auth.jwt() ->> 'email') in
      ('lucas@home2.film','oscar@home2.film','arthur@home2.film'));

create policy "fichiers retrait" on storage.objects for delete to authenticated
  using (bucket_id = 'fichiers'
    and (auth.jwt() ->> 'email') in ('lucas@home2.film','oscar@home2.film'));
