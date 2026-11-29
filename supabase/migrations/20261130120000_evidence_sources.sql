-- Evidence archive: also keep the sources behind the baseline indices and the resource library.
alter table evidence_items drop constraint if exists evidence_items_kind_check;
alter table evidence_items add constraint evidence_items_kind_check
  check (kind in ('x','radar','gazette','manual','source'));
