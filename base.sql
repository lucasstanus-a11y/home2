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

-- Les collections qui touchent à l'argent. Personne ne les lit sans être connecté :
-- ce n'est pas un masquage à l'écran, les lignes ne sortent pas de la base.
-- Un invité qui interrogerait l'API directement ne recevrait rien de tout ça.
drop policy if exists "lecture du non sensible" on regie;
create policy "lecture du non sensible" on regie
  for select
  to anon
  using (collection not in
    ('rentrees','depenses','prevision','remboursements','reglages','partenaires'));

-- Lucas, Oscar et Arthur, une fois connectés, voient tout.
drop policy if exists "lecture complete" on regie;
create policy "lecture complete" on regie
  for select
  to authenticated
  using (true);

-- Seuls les comptes connectés écrivent. Un visiteur ne peut rien créer ni modifier.
drop policy if exists "ecriture des connectes" on regie;
create policy "ecriture des connectes" on regie
  for all
  to authenticated
  using (true)
  with check (true);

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
