-- Flagged X posts (ElectionWatch folder) for the dashboards.
-- Anyone signed in can read; only emails in x_watch_editors can add or change posts.
create table if not exists x_watch_items (
  id          text primary key,              -- X post id
  url         text not null,
  handle      text,                          -- null = small account, withheld
  posted_on   date not null,
  views       integer,
  section     text not null check (section in ('violence','disinfo','stations','results','registration','id','nominations')),
  label       text not null,
  summary     text not null,                 -- our own words, never the post text
  source      text not null default 'auto',  -- seed | auto | manual
  reviewed    boolean not null default false,
  added_at    timestamptz not null default now()
);
create index if not exists x_watch_items_posted on x_watch_items (posted_on desc);

create table if not exists x_watch_editors (email text primary key);
alter table x_watch_editors enable row level security;  -- no policies: invisible to the API

alter table x_watch_items enable row level security;
drop policy if exists "read x watch" on x_watch_items;
create policy "read x watch" on x_watch_items for select using (true);
drop policy if exists "editors add x watch" on x_watch_items;
create policy "editors add x watch" on x_watch_items for insert to authenticated
  with check (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
drop policy if exists "editors change x watch" on x_watch_items;
create policy "editors change x watch" on x_watch_items for update to authenticated
  using (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));

insert into x_watch_items (id,url,handle,posted_on,views,section,label,summary,source) values
  ('2126717153566974344','https://x.com/litundunya/status/2126717153566974344','litundunya','2026-11-28',108754,'violence','Threat','Video of an aide to MP Oscar Sudi saying their side must win by any means, even if it takes Kenya to war.','seed'),
  ('2127021805890068698','https://x.com/i/web/status/2127021805890068698',null,'2026-11-29',102,'violence','Ethnic incitement','Post addressed to one ethnic community warning it has no monopoly on violence or power, framed around the presidency.','seed'),
  ('2059237279869084045','https://x.com/NyakundiReport/status/2059237279869084045','NyakundiReport','2026-05-26',2806,'violence','Ethnic incitement','Reports a video of opposition politicians urging Meru residents to reject a Cabinet Secretary on ethnic grounds and alleging banditry links.','seed'),
  ('2125588628713701411','https://x.com/ivymuthe/status/2125588628713701411','ivymuthe','2026-11-25',27352,'violence','Abusive language','Calls out insults and vulgar language traded by leaders on both sides, including an MP''s slur against a former president.','seed'),
  ('2125271687084036295','https://x.com/RadioGenKe/status/2125271687084036295','RadioGenKe','2026-11-24',397,'violence','News','President Ruto warns politicians against threatening mass protests and attacking IEBC ahead of 2027.','seed'),
  ('2081712301137375673','https://x.com/sholard_mancity/status/2081712301137375673','sholard_mancity','2026-07-27',18559,'violence','Ethnic mobilisation','Quotes a minister pledging over five million votes from northern counties in ethnic terms.','seed'),
  ('2094412007277752736','https://x.com/sholard_mancity/status/2094412007277752736','sholard_mancity','2026-08-31',6324,'violence','Ethnic mobilisation','Quotes an MP promising four million votes from one region for the President, framed as an ethnic bloc.','seed'),
  ('2125575392912191690','https://x.com/ivymuthe/status/2125575392912191690','ivymuthe','2026-11-25',39536,'disinfo','Reported claim','An MP claims an opposition senator would jail ruling-coalition leaders indefinitely if they lose in 2027.','seed'),
  ('1936114648077537641','https://x.com/sholard_mancity/status/1936114648077537641','sholard_mancity','2025-06-20',7949,'disinfo','Reported claim','Responds to an MP''s talk that the ruling side will ''steal'' the election, urging Kenyans to vote regardless.','seed'),
  ('2121254169096888376','https://x.com/sholard_mancity/status/2121254169096888376','sholard_mancity','2026-11-13',13036,'disinfo','Unverified claim','Alleges government talking points are being passed through opinion polls to look like independent findings.','seed'),
  ('2124506395592491504','https://x.com/MudgeRulf/status/2124506395592491504','MudgeRulf','2026-11-22',2242,'disinfo','Disputed','Rebuts another account''s claim about how many diaspora polling stations there are in the USA.','seed'),
  ('2124582217812709853','https://x.com/KipLecturer/status/2124582217812709853','KipLecturer','2026-11-22',35724,'disinfo','Unverified claim','Claims the President''s re-election plan depends on ballot materials for central counties arriving late or being misrouted north.','seed'),
  ('2054536849708777703','https://x.com/i/web/status/2054536849708777703',null,'2026-05-13',470,'disinfo','Unverified claim','Claims an IEBC public notice is a plan by the chair to ''steal'' the 2027 election for the President.','seed'),
  ('2048192243689775439','https://x.com/AnuarSaddat/status/2048192243689775439','AnuarSaddat','2026-04-26',5940,'disinfo','Alarmist rhetoric','Frames the 2027 election as deciding whether Kenya survives as a country.','seed'),
  ('2125549421257458022','https://x.com/vinguard254/status/2125549421257458022','vinguard254','2026-11-25',8362,'disinfo','Reported claim','A party official declares the President cannot rig 2027 or return to power.','seed'),
  ('1953092148951240819','https://x.com/AnuarSaddat/status/1953092148951240819','AnuarSaddat','2025-08-06',5474,'results','Unverified claim','Says the IEBC CEO proposed that media announce only results relayed by the state broadcaster, calling it a recipe for chaos.','seed'),
  ('2082496041094611407','https://x.com/SokoAnalyst/status/2082496041094611407','SokoAnalyst','2026-07-29',13154,'results','Check the bill','Says the Election Laws (Amendment) Bill, 2026 would delete the Elections Act clause requiring IEBC to livestream results.','seed'),
  ('2125170949724975515','https://x.com/QcMakhanu/status/2125170949724975515','QcMakhanu','2026-11-24',4435,'results','Analysis','Analysis of the legal uncertainty over livestreaming results, after courts struck parts of the provision.','seed'),
  ('2125674207711257052','https://x.com/C_NyaKundiH/status/2125674207711257052','C_NyaKundiH','2026-11-25',156882,'results','News','The opposition wants scanned Forms 34A and hourly turnout published on a public portal in 2027.','seed'),
  ('2125933565984588069','https://x.com/MarthaKarua/status/2125933565984588069','MarthaKarua','2026-11-26',255501,'results','Public figure','Dismisses a senator''s allegation as rumour-mongering and raises the opacity of IEBC.','seed'),
  ('2034516594135539986','https://x.com/SpiceFMKE/status/2034516594135539986','SpiceFMKE','2026-03-19',984,'results','News','A senator recalls the electoral reforms that followed the 2017 Supreme Court ruling.','seed'),
  ('2125082441077465586','https://x.com/i/web/status/2125082441077465586',null,'2026-11-24',420,'stations','Unverified claim','Claims there will ''guaranteed'' be ghost polling stations and calls for a register audit.','seed'),
  ('2125146630252884352','https://x.com/i/web/status/2125146630252884352',null,'2026-11-24',174,'registration','Unverified claim','Claims an IEBC register exercise is an excuse to tamper with the voters'' register.','seed'),
  ('2126042567817212389','https://x.com/CopShakurkihara/status/2126042567817212389','CopShakurkihara','2026-11-26',1087,'id','Unverified allegation','Alleges money is being given in exchange for ID cards and voter cards in areas where the President lacks support.','seed'),
  ('1974783776203919492','https://x.com/sholard_mancity/status/1974783776203919492','sholard_mancity','2025-10-05',155428,'id','Commentary','Urges scepticism about the government waiving the ID card fee until after 2027.','seed'),
  ('2052758255508574624','https://x.com/AnuarSaddat/status/2052758255508574624','AnuarSaddat','2026-05-08',84639,'nominations','Unverified claim','Claims a senatorial candidate was persuaded to withdraw from the Baringo by-election with promises of Cabinet posts.','seed'),
  ('2125294919795237020','https://x.com/makaumully/status/2125294919795237020','makaumully','2026-11-24',1731,'nominations','News','IEBC says a former Deputy President stays eligible to run until he exhausts all appeals.','seed')
on conflict (id) do nothing;
