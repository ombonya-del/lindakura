-- Chanzo? Episode 1, a special: "Why are young people not registering?" (no weekly claim round-up; one question, followed
-- through the data). Run once in the Supabase SQL Editor, after migrations 20261222140000 and 20261222150000.
-- It appears in the admin app under Chanzo → Episodes as "Script ready to check". Scripts also in data/chanzo/episode-1-*.txt.
-- Release: Friday 8 January 2027, 07:00 (publish_not_before). Approve and voice it whenever you like and listen in the
-- admin app: the Friday run won't publish it before the 8th. Don't press "Publish in KuraMaisha" by hand unless you mean
-- to release it early. While it is waiting, the Wednesday draft run makes no other episode.
insert into chanzo_episodes (number, status, publish_not_before, title_en, title_sw, claims, debate, script_en, script_sw, script_sheng)
overriding system value
select 1, 'ready', date '2027-01-08', $t$Why are young people not registering?$t$, $t$Kwa nini vijana hawajisajili kupiga kura?$t$,
  $j$[{"id": null, "claim": "Young people don't care about voting: they protest online and in the streets, but won't register.", "verdict": "MISLEADING", "evidence": "In TIFA's June 2026 survey, half of unregistered 18 to 24-year-olds said their main reason was having no ID or other documents; fewer than one in five said they had no interest. If you have no ID yet, start there.", "evidence_url": "https://www.tifaresearch.com/kenyas-road-to-2027-general-election-political-parties-presidential-contest-and-coalition-dynamics/", "claim_sw": "Vijana hawajali kupiga kura: wanaandamana mitandaoni na barabarani, lakini hawajisajili.", "evidence_sw": "Katika utafiti wa TIFA wa Juni 2026, nusu ya vijana wa miaka 18 hadi 24 wasiosajiliwa walisema sababu kuu ni kukosa kitambulisho au hati nyingine; chini ya mmoja kati ya watano walisema hawana hamu. Kama huna kitambulisho bado, anzia hapo."}, {"id": null, "claim": "The government is delaying IDs for young people in Mt Kenya, Western, Kisii, Ukambani and Nairobi, while parts of the Rift Valley get them in days.", "verdict": "UNVERIFIED", "evidence": "The government says there are no delays. Official KNBS figures for 2021 to 2024 show no shortfall in the named counties: young people applied at least as often as in the President's Rift Valley home counties, applications became cards at the same rate, and more were collected. The complaints concern 2026; county figures and waiting times for 2025 and 2026 are not public, and the·lu·thi is requesting them.", "evidence_url": "https://theluthi.org/#theluthi/pipeline", "claim_sw": "Serikali inachelewesha vitambulisho vya vijana Mlima Kenya, Magharibi, Kisii, Ukambani na Nairobi, huku sehemu za Bonde la Ufa zikivipata kwa siku chache.", "evidence_sw": "Serikali inasema hakuna ucheleweshaji. Takwimu rasmi za KNBS za 2021 hadi 2024 hazionyeshi upungufu katika kaunti zilizotajwa: vijana waliomba angalau mara nyingi kama katika kaunti za nyumbani za Rais katika Bonde la Ufa, maombi yaligeuzwa kuwa kadi kwa kiwango sawa, na nyingi zaidi zilichukuliwa. Malalamiko yanahusu 2026; takwimu za kaunti na muda wa kusubiri wa 2025 na 2026 si za umma, na the·lu·thi inaziomba."}]$j$::jsonb,
  $j$[{"id": "65163a123a12a94b5f9bf9cb", "url": "https://theluthi.org/#theluthi/pipeline", "source": "the·lu·thi", "date": "2026-12-22", "title": {"en": "Why are young people not registering to vote?", "sw": "Kwa nini vijana hawajisajili kupiga kura?"}, "why": {"en": "Different explanations for the youth registration gap, laid out fairly. No verdict.", "sw": "Maelezo tofauti ya pengo la usajili wa vijana, yamewekwa kwa haki. Hakuna uamuzi."}}]$j$::jsonb,
  $ep$TITLE: Why are young people not registering?
## INTRO
CHANZO: Sasa wasee! Welcome to Chanzo?, Episode One. And today, we are breaking our own rules.
CHANZO: Usually we check a few claims and move on. Today we take one big question and follow the evidence all the way: why are young people not registering to vote?
FACTCHEKA: It is the question of 2027, Chanzo. In 2024, young people filled the streets over the Finance Bill. Many of them said: next time, we settle it at the ballot.
CHANZO: Tuko kadi! But a vote needs a voter's card, and a voter's card needs an ID. So where are the young voters?
FACTCHEKA: Today we check two claims you hear everywhere. One: young people don't care. Two: IDs are being held back on purpose. And we tell you what to do before Monday, the eleventh of January, when registration comes to your ward.
## THE NUMBERS
CHANZO: FactCheka, start us off. How many young people are on the register?
FACTCHEKA: IEBC's register had twenty-five point four million voters on the eighth of December, up from twenty-two point one million at the last election.
FACTCHEKA: By our estimate from IEBC and census figures, only about fifty-five in every hundred Kenyans aged eighteen to thirty-five are registered. Among older adults, nearly everyone is.
FACTCHEKA: TIFA's June survey found the same gap. Fifty-seven percent of eighteen to twenty-four-year-olds said they were registered, against ninety-seven percent of those aged forty-five and above.
CHANZO: Almost half of the youngest voters, missing. That's a lot of empty seats at the table.
FACTCHEKA: And it is a big generation. A Nation analysis of census data says more than fourteen million Gen Z Kenyans will be old enough to vote in 2027.
## CLAIM 1
CHANZO: First claim. You hear it in every barbershop: "Young people don't care about voting. They tweet, they protest, but they won't register." Chanzo?
[BUZZER]
FACTCHEKA: Misleading. Some young people are not interested, but most of those who are not registered give a different reason.
FACTCHEKA: In TIFA's June survey, half of unregistered eighteen to twenty-four-year-olds said the main reason was that they had no ID or other documents. Fewer than one in five said they were not interested.
FACTCHEKA: A small survey by Africa Uncensored in Mathare found that three in every four young people meant to vote, but only about one in three was registered.
FACTCHEKA: So for many, the problem is not the will to vote. It is the paperwork that comes first. If you don't have an ID yet, start there today.
CHANZO: Not apathy. Paperwork. Noted!
## WHERE THE ID ROAD BREAKS
CHANZO: So let's follow the paperwork. FactCheka, are IDs harder to get now?
FACTCHEKA: In some ways, easier. First-time IDs are now free, and in February 2025 the government ended the extra vetting that border communities faced for decades.
FACTCHEKA: KNBS counted one point five million ID applications in 2025, the most in five years. The State Department says new IDs now take about ten days.
CHANZO: Then why do so many young people still say: no ID?
FACTCHEKA: One reason: many cards are printed and never picked up. In November, five hundred and fifty-seven thousand, nine hundred and thirty IDs were waiting at registration offices. Nearly four hundred thousand of them had waited for more than ten years.
FACTCHEKA: In Kisumu, the county's registration shortfall this year was blamed on uncollected IDs among eighteen to twenty-two-year-olds.
CHANZO: Wasee, your ID could be sitting in a drawer with your name on it!
FACTCHEKA: And the north? More IDs are being applied for there. Between 2022 and 2024, applications more than doubled in Wajir and nearly doubled in Garissa, while they fell across the country.
FACTCHEKA: But collection lags. Garissa collected fewer than half of the IDs produced for it in those four years. And adults of every age in the north are still far less likely to be registered than elsewhere. That gap was built over many years, and one change of rules will not close it overnight.
## CLAIM 2
CHANZO: Now the big one. Opposition leaders say the government is delaying IDs for young people in Mount Kenya, Western, Kisii, Ukambani and Nairobi, while parts of the Rift Valley get theirs in days. They call it voter suppression. Chanzo?
[BUZZER]
FACTCHEKA: Not yet verified. The public data does not prove it, and it does not rule it out.
FACTCHEKA: The government says there are no delays. The ruling party says the differences reflect how many people in each county were already registered.
FACTCHEKA: Here is what official KNBS figures show, up to 2024. In the counties named, young people applied for IDs at least as often as in the President's Rift Valley home counties. Their applications became cards at the same rate, and more of those cards were collected.
FACTCHEKA: But those figures end in 2024, and the complaints are about this year.
FACTCHEKA: Voter registration is different. Since 2022, the Rift Valley core has signed up about forty-two in every hundred adults who were not registered. In the counties named, about twenty-eight.
FACTCHEKA: But Nyanza did as well as the Rift. Nyeri, Kirinyaga, Murang'a and Kisii came close, and Uasin Gishu is behind them. So the gap does not follow political lines neatly.
FACTCHEKA: What would settle it is this year's figures: how long IDs take in each county, month by month. That data is not public. The·lu·thi is asking the State Department for it under the Access to Information Act, and we will bring you the answer.
CHANZO: A real gap. An unproven reason. Noted, and we're watching.
## DEBATE
CHANZO: So what explains the gap? Let's lay out what different people argue. No verdict.
FACTCHEKA: Opposition leaders argue it is deliberate: slow IDs and slow registration where the government is unpopular.
FACTCHEKA: The government and the ruling party argue it is about numbers: some counties were already well registered, others had more room to grow, and mobilisation differs from place to place.
FACTCHEKA: Others point to how Kenyans register. Many young people register at their rural home, not where they live in town. That makes Nairobi and Kiambu look lower than they really are.
FACTCHEKA: And young people themselves talk about distance, fares, offices that close before work ends, and not knowing when registration is on.
CHANZO: Many explanations. The data will tell us more. Until then, the best answer to a gap is to close it.
## WHAT YOU CAN DO
CHANZO: FactCheka, give the people the plan.
FACTCHEKA: One. If you applied for an ID, go and collect it. Ask at your chief's office or your registration office.
FACTCHEKA: Two. If you don't have an ID, apply now. First-time IDs are free.
FACTCHEKA: Three. From Monday, the eleventh of January, to the ninth of February, IEBC registration teams move from ward to ward. Find out when they will be in yours, and don't miss it. Take your ID or passport. It takes a few minutes.
FACTCHEKA: Four. If you face a delay, note where, when, and what you were told, and send it to us. We will check it, wherever it happens.
CHANZO: And bring a friend. Registration is a group project!
## OUTRO
CHANZO: Today's sources: IEBC, KNBS, TIFA Research, Africa Uncensored, the State Department for Immigration, and reporting by the Nation, The Standard and The Star. Thank you to them. The links are in KuraMaisha.
CHANZO: That's Chanzo?. 2027 starts at the registration desk.
CHANZO: Heard something about IDs or registration? Don't just forward it. Ask: Chanzo? Who says so?
CHANZO: Then send it to us, in the Chanzo? tab in KuraMaisha, as a voice note or in writing.
FACTCHEKA: And we will find out.
CHANZO: See you next Friday. Tuonane!$ep$,
  $ep$TITLE: Kwa nini vijana hawajisajili kupiga kura?
## INTRO
CHANZO: Sasa wasee! Karibuni Chanzo?, Kipindi cha Kwanza. Na leo, tunavunja sheria zetu wenyewe.
CHANZO: Kwa kawaida tunakagua madai machache na kuendelea. Leo tunachukua swali moja kubwa na kufuata ushahidi hadi mwisho: kwa nini vijana hawajisajili kupiga kura?
FACTCHEKA: Hili ndilo swali la 2027, Chanzo. Mwaka 2024, vijana walijaa barabarani kupinga Mswada wa Fedha. Wengi walisema: wakati ujao, tutamaliza mambo kwenye debe.
CHANZO: Tuko kadi! Lakini kura inahitaji kadi ya mpiga kura, na kadi ya mpiga kura inahitaji kitambulisho. Basi wapiga kura vijana wako wapi?
FACTCHEKA: Leo tunakagua madai mawili yanayosikika kila mahali. Kwanza: vijana hawajali. Pili: vitambulisho vinazuiliwa makusudi. Na tutakuambia la kufanya kabla ya Jumatatu, tarehe kumi na moja Januari, usajili utakapofika katika wadi yako.
## TAKWIMU
CHANZO: FactCheka, tuanzie hapo. Vijana wangapi wako kwenye daftari la wapiga kura?
FACTCHEKA: Daftari la IEBC lilikuwa na wapiga kura milioni ishirini na tano nukta nne tarehe nane Desemba, kutoka milioni ishirini na mbili nukta moja katika uchaguzi uliopita.
FACTCHEKA: Kwa makadirio yetu kutoka takwimu za IEBC na sensa, ni takriban vijana hamsini na watano tu kati ya kila mia moja wenye umri wa miaka kumi na minane hadi thelathini na tano waliosajiliwa. Kwa watu wazima zaidi, karibu wote wamesajiliwa.
FACTCHEKA: Utafiti wa TIFA wa Juni ulionyesha pengo hilo hilo. Asilimia hamsini na saba ya vijana wa miaka kumi na minane hadi ishirini na minne walisema wamesajiliwa, ikilinganishwa na asilimia tisini na saba ya walio na miaka arobaini na mitano na zaidi.
CHANZO: Karibu nusu ya wapiga kura wachanga zaidi, hawapo. Hivyo ni viti vingi vitupu mezani.
FACTCHEKA: Na ni kizazi kikubwa. Uchambuzi wa Nation wa takwimu za sensa unasema zaidi ya Wakenya milioni kumi na nne wa Gen Z watakuwa na umri wa kupiga kura mwaka 2027.
## CLAIM 1
CHANZO: Dai la kwanza. Unalisikia kila kinyozi: "Vijana hawajali kupiga kura. Wanatweet, wanaandamana, lakini hawatajisajili." Chanzo?
[BUZZER]
FACTCHEKA: Inapotosha. Baadhi ya vijana hawana hamu, lakini wengi wa wasiosajiliwa wanatoa sababu tofauti.
FACTCHEKA: Katika utafiti wa TIFA wa Juni, nusu ya vijana wa miaka kumi na minane hadi ishirini na minne wasiosajiliwa walisema sababu kuu ni kwamba hawana kitambulisho au hati nyingine. Chini ya mmoja kati ya watano walisema hawana hamu.
FACTCHEKA: Utafiti mdogo wa Africa Uncensored huko Mathare ulipata kwamba vijana watatu kati ya kila wanne walinuia kupiga kura, lakini ni takriban mmoja tu kati ya watatu aliyesajiliwa.
FACTCHEKA: Kwa hivyo kwa wengi, tatizo si nia ya kupiga kura. Ni makaratasi yanayokuja kwanza. Kama huna kitambulisho bado, anzia hapo leo.
CHANZO: Si kutojali. Ni makaratasi. Tumesikia!
## KITAMBULISHO KINAKWAMA WAPI
CHANZO: Basi tufuate makaratasi. FactCheka, je, ni vigumu zaidi kupata kitambulisho sasa?
FACTCHEKA: Kwa namna fulani, ni rahisi zaidi. Kitambulisho cha kwanza sasa ni bure, na Februari 2025 serikali ilikomesha uhakiki wa ziada ambao jamii za mpakani zilikabiliwa nao kwa miongo mingi.
FACTCHEKA: KNBS ilihesabu maombi milioni moja nukta tano ya vitambulisho mwaka 2025, mengi zaidi katika miaka mitano. Idara ya Uhamiaji inasema vitambulisho vipya sasa huchukua takriban siku kumi.
CHANZO: Basi kwa nini vijana wengi bado wanasema: sina kitambulisho?
FACTCHEKA: Sababu moja: kadi nyingi huchapishwa na hazichukuliwi kamwe. Mwezi Novemba, vitambulisho laki tano hamsini na saba elfu, mia tisa thelathini vilikuwa vinasubiri katika ofisi za usajili. Karibu laki nne kati yake vilikuwa vimesubiri kwa zaidi ya miaka kumi.
FACTCHEKA: Huko Kisumu, upungufu wa usajili wa kaunti mwaka huu ulilaumiwa kwa vitambulisho visivyochukuliwa miongoni mwa vijana wa miaka kumi na minane hadi ishirini na miwili.
CHANZO: Wasee, kitambulisho chako kinaweza kuwa kimelala kwenye droo na jina lako juu yake!
FACTCHEKA: Na kaskazini? Vitambulisho vingi zaidi vinaombwa huko. Kati ya 2022 na 2024, maombi yaliongezeka zaidi ya mara mbili Wajir na karibu mara mbili Garissa, huku yakipungua kote nchini.
FACTCHEKA: Lakini uchukuaji uko nyuma. Garissa ilichukua chini ya nusu ya vitambulisho vilivyotengenezwa kwa ajili yake katika miaka hiyo minne. Na watu wazima wa kila umri kaskazini bado wana uwezekano mdogo zaidi wa kusajiliwa kuliko kwingineko. Pengo hilo lilijengwa kwa miaka mingi, na mabadiliko ya sheria mara moja hayatalifunga kwa usiku mmoja.
## CLAIM 2
CHANZO: Sasa lile kubwa. Viongozi wa upinzani wanasema serikali inachelewesha vitambulisho vya vijana Mlima Kenya, Magharibi, Kisii, Ukambani na Nairobi, huku sehemu za Bonde la Ufa zikivipata kwa siku chache. Wanaita hili ukandamizaji wa wapiga kura. Chanzo?
[BUZZER]
FACTCHEKA: Haijathibitishwa. Takwimu za umma haziyathibitishi madai haya, wala haziyakanushi.
FACTCHEKA: Serikali inasema hakuna ucheleweshaji. Chama tawala kinasema tofauti hizo zinaonyesha ni watu wangapi katika kila kaunti walikuwa tayari wamesajiliwa.
FACTCHEKA: Hiki ndicho takwimu rasmi za KNBS zinaonyesha, hadi 2024. Katika kaunti zilizotajwa, vijana waliomba vitambulisho angalau mara nyingi kama katika kaunti za nyumbani za Rais katika Bonde la Ufa. Maombi yao yaligeuzwa kuwa kadi kwa kiwango sawa, na nyingi zaidi kati ya kadi hizo zilichukuliwa.
FACTCHEKA: Lakini takwimu hizo zinaishia 2024, na malalamiko yanahusu mwaka huu.
FACTCHEKA: Usajili wa wapiga kura ni tofauti. Tangu 2022, kiini cha Bonde la Ufa kimesajili takriban watu wazima arobaini na wawili kati ya kila mia moja waliokuwa hawajasajiliwa. Katika kaunti zilizotajwa, takriban ishirini na wanane.
FACTCHEKA: Lakini Nyanza ilifanya vizuri sawa na Bonde la Ufa. Nyeri, Kirinyaga, Murang'a na Kisii zilikaribia, na Uasin Gishu iko nyuma yao. Kwa hivyo pengo hili halifuati mistari ya kisiasa moja kwa moja.
FACTCHEKA: Kinachoweza kumaliza swali hili ni takwimu za mwaka huu: muda ambao vitambulisho huchukua katika kila kaunti, mwezi kwa mwezi. Takwimu hizo si za umma. The·lu·thi inaziomba kutoka Idara ya Uhamiaji chini ya Sheria ya Kupata Habari, na tutakuletea jibu.
CHANZO: Pengo la kweli. Sababu ambayo haijathibitishwa. Tumesikia, na tunafuatilia.
## DEBATE
CHANZO: Basi nini kinaeleza pengo hili? Tuweke wazi hoja za pande tofauti. Hakuna uamuzi.
FACTCHEKA: Viongozi wa upinzani wanasema ni makusudi: vitambulisho vya polepole na usajili wa polepole pale ambapo serikali haipendwi.
FACTCHEKA: Serikali na chama tawala wanasema ni suala la idadi: kaunti zingine tayari zilikuwa zimesajili wengi, zingine zilikuwa na nafasi zaidi ya kukua, na uhamasishaji unatofautiana mahali hadi mahali.
FACTCHEKA: Wengine wanaangalia jinsi Wakenya wanavyojisajili. Vijana wengi hujisajili nyumbani mashambani, si pale wanapoishi mjini. Hilo hufanya Nairobi na Kiambu zionekane chini kuliko zilivyo kweli.
FACTCHEKA: Na vijana wenyewe wanazungumzia umbali, nauli, ofisi zinazofungwa kabla kazi haijaisha, na kutojua usajili unafanyika lini.
CHANZO: Maelezo mengi. Takwimu zitatueleza zaidi. Hadi hapo, jibu bora kwa pengo ni kulifunga.
## UNACHOWEZA KUFANYA
CHANZO: FactCheka, wape watu mpango.
FACTCHEKA: Moja. Kama uliomba kitambulisho, nenda ukakichukue. Uliza katika ofisi ya chifu au ofisi ya usajili.
FACTCHEKA: Mbili. Kama huna kitambulisho, omba sasa. Kitambulisho cha kwanza ni bure.
FACTCHEKA: Tatu. Kuanzia Jumatatu, tarehe kumi na moja Januari, hadi tarehe tisa Februari, timu za usajili za IEBC zitazunguka kutoka wadi moja hadi nyingine. Jua lini watafika katika wadi yako, na usikose. Beba kitambulisho chako au pasipoti. Inachukua dakika chache.
FACTCHEKA: Nne. Ukikumbana na ucheleweshaji, andika wapi, lini, na uliambiwa nini, kisha ututumie. Tutalikagua, popote litakapotokea.
CHANZO: Na mlete rafiki. Usajili ni kazi ya kikundi!
## OUTRO
CHANZO: Vyanzo vya leo: IEBC, KNBS, TIFA Research, Africa Uncensored, Idara ya Uhamiaji, na habari za Nation, The Standard na The Star. Asanteni. Viungo viko KuraMaisha.
CHANZO: Hiyo ndiyo Chanzo?. 2027 inaanzia kwenye meza ya usajili.
CHANZO: Umesikia jambo kuhusu vitambulisho au usajili? Usilisambaze tu. Uliza: Chanzo? Nani anasema?
CHANZO: Kisha tutumie, kwenye kichupo cha Chanzo? ndani ya KuraMaisha, kwa ujumbe wa sauti au kwa maandishi.
FACTCHEKA: Na tutachunguza.
CHANZO: Tuonane Ijumaa ijayo. Tuonane!$ep$,
  $ep$## CLAIM 1
CHANZO: Wasee, kila kinyozi utasikia hii: eti vijana hawajali kura. Wanatweet, wanaandamana, lakini hawataji-register. Chanzo?
[BUZZER]
FACTCHEKA: Hiyo inapotosha. Wengine hawana interest, sawa. Lakini wengi wa wale hawajajiandikisha wanasema ni kitu ingine.
FACTCHEKA: Kwa survey ya TIFA ya June, nusu ya vijana wa miaka kumi na nane hadi ishirini na nne ambao hawaja-register walisema shida kubwa ni hawana ID ama documents. Chini ya mmoja kwa kila watano ndio walisema hawana interest.
FACTCHEKA: Survey ndogo ya Africa Uncensored kule Mathare ilipata vijana watatu kwa kila wanne wanataka kupiga kura, lakini ni kama mmoja kwa kila watatu tu ame-register.
FACTCHEKA: So si kwamba hawataki kura. Ni makaratasi. Kama huna ID, anza na hiyo leo.
## CLAIM 2
CHANZO: Sasa ile kubwa. Upinzani unasema serikali inachelewesha ID za vijana Mlima Kenya, Western, Kisii, Ukambani na Nairobi, lakini sehemu za Rift Valley wanapata kwa siku chache. Wanaita hiyo voter suppression. Chanzo?
[BUZZER]
FACTCHEKA: Hii haijathibitishwa. Data ya umma haionyeshi ni ukweli, na pia haionyeshi ni uongo.
FACTCHEKA: Serikali inasema hakuna delays. Data rasmi ya KNBS mpaka 2024: kwa hizo kaunti, vijana waliomba ID kama tu wale wa kaunti za nyumbani za Rais Rift Valley, ID zilitengenezwa kwa rate moja, na zaidi zilichukuliwa. Lakini hiyo data inaishia 2024, na malalamiko ni ya mwaka huu.
FACTCHEKA: Lakini kwa ku-register kama wapiga kura, Rift Valley iko mbele. Ingawa Nyanza nayo iko juu hivyo hivyo, na Nyeri, Kirinyaga, Murang'a na Kisii ziko karibu. So pengo halifuati siasa straight.
FACTCHEKA: Kitu itamaliza hii story ni ID huchukua muda gani kila kaunti. Hiyo data haiko public. The·lu·thi inaiitisha, na tutakuletea jibu. Wewe, collect ID yako, na u-register: kuanzia tarehe kumi na moja January, ma-team za IEBC watakuwa wakizunguka ma-ward. Jua siku watafika kwa yako.$ep$
where not exists (select 1 from chanzo_episodes where number = 1);
-- Already loaded from an earlier version and not yet voiced? Bring it up to date (KNBS county figures).
update chanzo_episodes set claims = $j$[{"id": null, "claim": "Young people don't care about voting: they protest online and in the streets, but won't register.", "verdict": "MISLEADING", "evidence": "In TIFA's June 2026 survey, half of unregistered 18 to 24-year-olds said their main reason was having no ID or other documents; fewer than one in five said they had no interest. If you have no ID yet, start there.", "evidence_url": "https://www.tifaresearch.com/kenyas-road-to-2027-general-election-political-parties-presidential-contest-and-coalition-dynamics/", "claim_sw": "Vijana hawajali kupiga kura: wanaandamana mitandaoni na barabarani, lakini hawajisajili.", "evidence_sw": "Katika utafiti wa TIFA wa Juni 2026, nusu ya vijana wa miaka 18 hadi 24 wasiosajiliwa walisema sababu kuu ni kukosa kitambulisho au hati nyingine; chini ya mmoja kati ya watano walisema hawana hamu. Kama huna kitambulisho bado, anzia hapo."}, {"id": null, "claim": "The government is delaying IDs for young people in Mt Kenya, Western, Kisii, Ukambani and Nairobi, while parts of the Rift Valley get them in days.", "verdict": "UNVERIFIED", "evidence": "The government says there are no delays. Official KNBS figures for 2021 to 2024 show no shortfall in the named counties: young people applied at least as often as in the President's Rift Valley home counties, applications became cards at the same rate, and more were collected. The complaints concern 2026; county figures and waiting times for 2025 and 2026 are not public, and the·lu·thi is requesting them.", "evidence_url": "https://theluthi.org/#theluthi/pipeline", "claim_sw": "Serikali inachelewesha vitambulisho vya vijana Mlima Kenya, Magharibi, Kisii, Ukambani na Nairobi, huku sehemu za Bonde la Ufa zikivipata kwa siku chache.", "evidence_sw": "Serikali inasema hakuna ucheleweshaji. Takwimu rasmi za KNBS za 2021 hadi 2024 hazionyeshi upungufu katika kaunti zilizotajwa: vijana waliomba angalau mara nyingi kama katika kaunti za nyumbani za Rais katika Bonde la Ufa, maombi yaligeuzwa kuwa kadi kwa kiwango sawa, na nyingi zaidi zilichukuliwa. Malalamiko yanahusu 2026; takwimu za kaunti na muda wa kusubiri wa 2025 na 2026 si za umma, na the·lu·thi inaziomba."}]$j$::jsonb,
  script_en = $ep$TITLE: Why are young people not registering?
## INTRO
CHANZO: Sasa wasee! Welcome to Chanzo?, Episode One. And today, we are breaking our own rules.
CHANZO: Usually we check a few claims and move on. Today we take one big question and follow the evidence all the way: why are young people not registering to vote?
FACTCHEKA: It is the question of 2027, Chanzo. In 2024, young people filled the streets over the Finance Bill. Many of them said: next time, we settle it at the ballot.
CHANZO: Tuko kadi! But a vote needs a voter's card, and a voter's card needs an ID. So where are the young voters?
FACTCHEKA: Today we check two claims you hear everywhere. One: young people don't care. Two: IDs are being held back on purpose. And we tell you what to do before Monday, the eleventh of January, when registration comes to your ward.
## THE NUMBERS
CHANZO: FactCheka, start us off. How many young people are on the register?
FACTCHEKA: IEBC's register had twenty-five point four million voters on the eighth of December, up from twenty-two point one million at the last election.
FACTCHEKA: By our estimate from IEBC and census figures, only about fifty-five in every hundred Kenyans aged eighteen to thirty-five are registered. Among older adults, nearly everyone is.
FACTCHEKA: TIFA's June survey found the same gap. Fifty-seven percent of eighteen to twenty-four-year-olds said they were registered, against ninety-seven percent of those aged forty-five and above.
CHANZO: Almost half of the youngest voters, missing. That's a lot of empty seats at the table.
FACTCHEKA: And it is a big generation. A Nation analysis of census data says more than fourteen million Gen Z Kenyans will be old enough to vote in 2027.
## CLAIM 1
CHANZO: First claim. You hear it in every barbershop: "Young people don't care about voting. They tweet, they protest, but they won't register." Chanzo?
[BUZZER]
FACTCHEKA: Misleading. Some young people are not interested, but most of those who are not registered give a different reason.
FACTCHEKA: In TIFA's June survey, half of unregistered eighteen to twenty-four-year-olds said the main reason was that they had no ID or other documents. Fewer than one in five said they were not interested.
FACTCHEKA: A small survey by Africa Uncensored in Mathare found that three in every four young people meant to vote, but only about one in three was registered.
FACTCHEKA: So for many, the problem is not the will to vote. It is the paperwork that comes first. If you don't have an ID yet, start there today.
CHANZO: Not apathy. Paperwork. Noted!
## WHERE THE ID ROAD BREAKS
CHANZO: So let's follow the paperwork. FactCheka, are IDs harder to get now?
FACTCHEKA: In some ways, easier. First-time IDs are now free, and in February 2025 the government ended the extra vetting that border communities faced for decades.
FACTCHEKA: KNBS counted one point five million ID applications in 2025, the most in five years. The State Department says new IDs now take about ten days.
CHANZO: Then why do so many young people still say: no ID?
FACTCHEKA: One reason: many cards are printed and never picked up. In November, five hundred and fifty-seven thousand, nine hundred and thirty IDs were waiting at registration offices. Nearly four hundred thousand of them had waited for more than ten years.
FACTCHEKA: In Kisumu, the county's registration shortfall this year was blamed on uncollected IDs among eighteen to twenty-two-year-olds.
CHANZO: Wasee, your ID could be sitting in a drawer with your name on it!
FACTCHEKA: And the north? More IDs are being applied for there. Between 2022 and 2024, applications more than doubled in Wajir and nearly doubled in Garissa, while they fell across the country.
FACTCHEKA: But collection lags. Garissa collected fewer than half of the IDs produced for it in those four years. And adults of every age in the north are still far less likely to be registered than elsewhere. That gap was built over many years, and one change of rules will not close it overnight.
## CLAIM 2
CHANZO: Now the big one. Opposition leaders say the government is delaying IDs for young people in Mount Kenya, Western, Kisii, Ukambani and Nairobi, while parts of the Rift Valley get theirs in days. They call it voter suppression. Chanzo?
[BUZZER]
FACTCHEKA: Not yet verified. The public data does not prove it, and it does not rule it out.
FACTCHEKA: The government says there are no delays. The ruling party says the differences reflect how many people in each county were already registered.
FACTCHEKA: Here is what official KNBS figures show, up to 2024. In the counties named, young people applied for IDs at least as often as in the President's Rift Valley home counties. Their applications became cards at the same rate, and more of those cards were collected.
FACTCHEKA: But those figures end in 2024, and the complaints are about this year.
FACTCHEKA: Voter registration is different. Since 2022, the Rift Valley core has signed up about forty-two in every hundred adults who were not registered. In the counties named, about twenty-eight.
FACTCHEKA: But Nyanza did as well as the Rift. Nyeri, Kirinyaga, Murang'a and Kisii came close, and Uasin Gishu is behind them. So the gap does not follow political lines neatly.
FACTCHEKA: What would settle it is this year's figures: how long IDs take in each county, month by month. That data is not public. The·lu·thi is asking the State Department for it under the Access to Information Act, and we will bring you the answer.
CHANZO: A real gap. An unproven reason. Noted, and we're watching.
## DEBATE
CHANZO: So what explains the gap? Let's lay out what different people argue. No verdict.
FACTCHEKA: Opposition leaders argue it is deliberate: slow IDs and slow registration where the government is unpopular.
FACTCHEKA: The government and the ruling party argue it is about numbers: some counties were already well registered, others had more room to grow, and mobilisation differs from place to place.
FACTCHEKA: Others point to how Kenyans register. Many young people register at their rural home, not where they live in town. That makes Nairobi and Kiambu look lower than they really are.
FACTCHEKA: And young people themselves talk about distance, fares, offices that close before work ends, and not knowing when registration is on.
CHANZO: Many explanations. The data will tell us more. Until then, the best answer to a gap is to close it.
## WHAT YOU CAN DO
CHANZO: FactCheka, give the people the plan.
FACTCHEKA: One. If you applied for an ID, go and collect it. Ask at your chief's office or your registration office.
FACTCHEKA: Two. If you don't have an ID, apply now. First-time IDs are free.
FACTCHEKA: Three. From Monday, the eleventh of January, to the ninth of February, IEBC registration teams move from ward to ward. Find out when they will be in yours, and don't miss it. Take your ID or passport. It takes a few minutes.
FACTCHEKA: Four. If you face a delay, note where, when, and what you were told, and send it to us. We will check it, wherever it happens.
CHANZO: And bring a friend. Registration is a group project!
## OUTRO
CHANZO: Today's sources: IEBC, KNBS, TIFA Research, Africa Uncensored, the State Department for Immigration, and reporting by the Nation, The Standard and The Star. Thank you to them. The links are in KuraMaisha.
CHANZO: That's Chanzo?. 2027 starts at the registration desk.
CHANZO: Heard something about IDs or registration? Don't just forward it. Ask: Chanzo? Who says so?
CHANZO: Then send it to us, in the Chanzo? tab in KuraMaisha, as a voice note or in writing.
FACTCHEKA: And we will find out.
CHANZO: See you next Friday. Tuonane!$ep$, script_sw = $ep$TITLE: Kwa nini vijana hawajisajili kupiga kura?
## INTRO
CHANZO: Sasa wasee! Karibuni Chanzo?, Kipindi cha Kwanza. Na leo, tunavunja sheria zetu wenyewe.
CHANZO: Kwa kawaida tunakagua madai machache na kuendelea. Leo tunachukua swali moja kubwa na kufuata ushahidi hadi mwisho: kwa nini vijana hawajisajili kupiga kura?
FACTCHEKA: Hili ndilo swali la 2027, Chanzo. Mwaka 2024, vijana walijaa barabarani kupinga Mswada wa Fedha. Wengi walisema: wakati ujao, tutamaliza mambo kwenye debe.
CHANZO: Tuko kadi! Lakini kura inahitaji kadi ya mpiga kura, na kadi ya mpiga kura inahitaji kitambulisho. Basi wapiga kura vijana wako wapi?
FACTCHEKA: Leo tunakagua madai mawili yanayosikika kila mahali. Kwanza: vijana hawajali. Pili: vitambulisho vinazuiliwa makusudi. Na tutakuambia la kufanya kabla ya Jumatatu, tarehe kumi na moja Januari, usajili utakapofika katika wadi yako.
## TAKWIMU
CHANZO: FactCheka, tuanzie hapo. Vijana wangapi wako kwenye daftari la wapiga kura?
FACTCHEKA: Daftari la IEBC lilikuwa na wapiga kura milioni ishirini na tano nukta nne tarehe nane Desemba, kutoka milioni ishirini na mbili nukta moja katika uchaguzi uliopita.
FACTCHEKA: Kwa makadirio yetu kutoka takwimu za IEBC na sensa, ni takriban vijana hamsini na watano tu kati ya kila mia moja wenye umri wa miaka kumi na minane hadi thelathini na tano waliosajiliwa. Kwa watu wazima zaidi, karibu wote wamesajiliwa.
FACTCHEKA: Utafiti wa TIFA wa Juni ulionyesha pengo hilo hilo. Asilimia hamsini na saba ya vijana wa miaka kumi na minane hadi ishirini na minne walisema wamesajiliwa, ikilinganishwa na asilimia tisini na saba ya walio na miaka arobaini na mitano na zaidi.
CHANZO: Karibu nusu ya wapiga kura wachanga zaidi, hawapo. Hivyo ni viti vingi vitupu mezani.
FACTCHEKA: Na ni kizazi kikubwa. Uchambuzi wa Nation wa takwimu za sensa unasema zaidi ya Wakenya milioni kumi na nne wa Gen Z watakuwa na umri wa kupiga kura mwaka 2027.
## CLAIM 1
CHANZO: Dai la kwanza. Unalisikia kila kinyozi: "Vijana hawajali kupiga kura. Wanatweet, wanaandamana, lakini hawatajisajili." Chanzo?
[BUZZER]
FACTCHEKA: Inapotosha. Baadhi ya vijana hawana hamu, lakini wengi wa wasiosajiliwa wanatoa sababu tofauti.
FACTCHEKA: Katika utafiti wa TIFA wa Juni, nusu ya vijana wa miaka kumi na minane hadi ishirini na minne wasiosajiliwa walisema sababu kuu ni kwamba hawana kitambulisho au hati nyingine. Chini ya mmoja kati ya watano walisema hawana hamu.
FACTCHEKA: Utafiti mdogo wa Africa Uncensored huko Mathare ulipata kwamba vijana watatu kati ya kila wanne walinuia kupiga kura, lakini ni takriban mmoja tu kati ya watatu aliyesajiliwa.
FACTCHEKA: Kwa hivyo kwa wengi, tatizo si nia ya kupiga kura. Ni makaratasi yanayokuja kwanza. Kama huna kitambulisho bado, anzia hapo leo.
CHANZO: Si kutojali. Ni makaratasi. Tumesikia!
## KITAMBULISHO KINAKWAMA WAPI
CHANZO: Basi tufuate makaratasi. FactCheka, je, ni vigumu zaidi kupata kitambulisho sasa?
FACTCHEKA: Kwa namna fulani, ni rahisi zaidi. Kitambulisho cha kwanza sasa ni bure, na Februari 2025 serikali ilikomesha uhakiki wa ziada ambao jamii za mpakani zilikabiliwa nao kwa miongo mingi.
FACTCHEKA: KNBS ilihesabu maombi milioni moja nukta tano ya vitambulisho mwaka 2025, mengi zaidi katika miaka mitano. Idara ya Uhamiaji inasema vitambulisho vipya sasa huchukua takriban siku kumi.
CHANZO: Basi kwa nini vijana wengi bado wanasema: sina kitambulisho?
FACTCHEKA: Sababu moja: kadi nyingi huchapishwa na hazichukuliwi kamwe. Mwezi Novemba, vitambulisho laki tano hamsini na saba elfu, mia tisa thelathini vilikuwa vinasubiri katika ofisi za usajili. Karibu laki nne kati yake vilikuwa vimesubiri kwa zaidi ya miaka kumi.
FACTCHEKA: Huko Kisumu, upungufu wa usajili wa kaunti mwaka huu ulilaumiwa kwa vitambulisho visivyochukuliwa miongoni mwa vijana wa miaka kumi na minane hadi ishirini na miwili.
CHANZO: Wasee, kitambulisho chako kinaweza kuwa kimelala kwenye droo na jina lako juu yake!
FACTCHEKA: Na kaskazini? Vitambulisho vingi zaidi vinaombwa huko. Kati ya 2022 na 2024, maombi yaliongezeka zaidi ya mara mbili Wajir na karibu mara mbili Garissa, huku yakipungua kote nchini.
FACTCHEKA: Lakini uchukuaji uko nyuma. Garissa ilichukua chini ya nusu ya vitambulisho vilivyotengenezwa kwa ajili yake katika miaka hiyo minne. Na watu wazima wa kila umri kaskazini bado wana uwezekano mdogo zaidi wa kusajiliwa kuliko kwingineko. Pengo hilo lilijengwa kwa miaka mingi, na mabadiliko ya sheria mara moja hayatalifunga kwa usiku mmoja.
## CLAIM 2
CHANZO: Sasa lile kubwa. Viongozi wa upinzani wanasema serikali inachelewesha vitambulisho vya vijana Mlima Kenya, Magharibi, Kisii, Ukambani na Nairobi, huku sehemu za Bonde la Ufa zikivipata kwa siku chache. Wanaita hili ukandamizaji wa wapiga kura. Chanzo?
[BUZZER]
FACTCHEKA: Haijathibitishwa. Takwimu za umma haziyathibitishi madai haya, wala haziyakanushi.
FACTCHEKA: Serikali inasema hakuna ucheleweshaji. Chama tawala kinasema tofauti hizo zinaonyesha ni watu wangapi katika kila kaunti walikuwa tayari wamesajiliwa.
FACTCHEKA: Hiki ndicho takwimu rasmi za KNBS zinaonyesha, hadi 2024. Katika kaunti zilizotajwa, vijana waliomba vitambulisho angalau mara nyingi kama katika kaunti za nyumbani za Rais katika Bonde la Ufa. Maombi yao yaligeuzwa kuwa kadi kwa kiwango sawa, na nyingi zaidi kati ya kadi hizo zilichukuliwa.
FACTCHEKA: Lakini takwimu hizo zinaishia 2024, na malalamiko yanahusu mwaka huu.
FACTCHEKA: Usajili wa wapiga kura ni tofauti. Tangu 2022, kiini cha Bonde la Ufa kimesajili takriban watu wazima arobaini na wawili kati ya kila mia moja waliokuwa hawajasajiliwa. Katika kaunti zilizotajwa, takriban ishirini na wanane.
FACTCHEKA: Lakini Nyanza ilifanya vizuri sawa na Bonde la Ufa. Nyeri, Kirinyaga, Murang'a na Kisii zilikaribia, na Uasin Gishu iko nyuma yao. Kwa hivyo pengo hili halifuati mistari ya kisiasa moja kwa moja.
FACTCHEKA: Kinachoweza kumaliza swali hili ni takwimu za mwaka huu: muda ambao vitambulisho huchukua katika kila kaunti, mwezi kwa mwezi. Takwimu hizo si za umma. The·lu·thi inaziomba kutoka Idara ya Uhamiaji chini ya Sheria ya Kupata Habari, na tutakuletea jibu.
CHANZO: Pengo la kweli. Sababu ambayo haijathibitishwa. Tumesikia, na tunafuatilia.
## DEBATE
CHANZO: Basi nini kinaeleza pengo hili? Tuweke wazi hoja za pande tofauti. Hakuna uamuzi.
FACTCHEKA: Viongozi wa upinzani wanasema ni makusudi: vitambulisho vya polepole na usajili wa polepole pale ambapo serikali haipendwi.
FACTCHEKA: Serikali na chama tawala wanasema ni suala la idadi: kaunti zingine tayari zilikuwa zimesajili wengi, zingine zilikuwa na nafasi zaidi ya kukua, na uhamasishaji unatofautiana mahali hadi mahali.
FACTCHEKA: Wengine wanaangalia jinsi Wakenya wanavyojisajili. Vijana wengi hujisajili nyumbani mashambani, si pale wanapoishi mjini. Hilo hufanya Nairobi na Kiambu zionekane chini kuliko zilivyo kweli.
FACTCHEKA: Na vijana wenyewe wanazungumzia umbali, nauli, ofisi zinazofungwa kabla kazi haijaisha, na kutojua usajili unafanyika lini.
CHANZO: Maelezo mengi. Takwimu zitatueleza zaidi. Hadi hapo, jibu bora kwa pengo ni kulifunga.
## UNACHOWEZA KUFANYA
CHANZO: FactCheka, wape watu mpango.
FACTCHEKA: Moja. Kama uliomba kitambulisho, nenda ukakichukue. Uliza katika ofisi ya chifu au ofisi ya usajili.
FACTCHEKA: Mbili. Kama huna kitambulisho, omba sasa. Kitambulisho cha kwanza ni bure.
FACTCHEKA: Tatu. Kuanzia Jumatatu, tarehe kumi na moja Januari, hadi tarehe tisa Februari, timu za usajili za IEBC zitazunguka kutoka wadi moja hadi nyingine. Jua lini watafika katika wadi yako, na usikose. Beba kitambulisho chako au pasipoti. Inachukua dakika chache.
FACTCHEKA: Nne. Ukikumbana na ucheleweshaji, andika wapi, lini, na uliambiwa nini, kisha ututumie. Tutalikagua, popote litakapotokea.
CHANZO: Na mlete rafiki. Usajili ni kazi ya kikundi!
## OUTRO
CHANZO: Vyanzo vya leo: IEBC, KNBS, TIFA Research, Africa Uncensored, Idara ya Uhamiaji, na habari za Nation, The Standard na The Star. Asanteni. Viungo viko KuraMaisha.
CHANZO: Hiyo ndiyo Chanzo?. 2027 inaanzia kwenye meza ya usajili.
CHANZO: Umesikia jambo kuhusu vitambulisho au usajili? Usilisambaze tu. Uliza: Chanzo? Nani anasema?
CHANZO: Kisha tutumie, kwenye kichupo cha Chanzo? ndani ya KuraMaisha, kwa ujumbe wa sauti au kwa maandishi.
FACTCHEKA: Na tutachunguza.
CHANZO: Tuonane Ijumaa ijayo. Tuonane!$ep$, script_sheng = $ep$## CLAIM 1
CHANZO: Wasee, kila kinyozi utasikia hii: eti vijana hawajali kura. Wanatweet, wanaandamana, lakini hawataji-register. Chanzo?
[BUZZER]
FACTCHEKA: Hiyo inapotosha. Wengine hawana interest, sawa. Lakini wengi wa wale hawajajiandikisha wanasema ni kitu ingine.
FACTCHEKA: Kwa survey ya TIFA ya June, nusu ya vijana wa miaka kumi na nane hadi ishirini na nne ambao hawaja-register walisema shida kubwa ni hawana ID ama documents. Chini ya mmoja kwa kila watano ndio walisema hawana interest.
FACTCHEKA: Survey ndogo ya Africa Uncensored kule Mathare ilipata vijana watatu kwa kila wanne wanataka kupiga kura, lakini ni kama mmoja kwa kila watatu tu ame-register.
FACTCHEKA: So si kwamba hawataki kura. Ni makaratasi. Kama huna ID, anza na hiyo leo.
## CLAIM 2
CHANZO: Sasa ile kubwa. Upinzani unasema serikali inachelewesha ID za vijana Mlima Kenya, Western, Kisii, Ukambani na Nairobi, lakini sehemu za Rift Valley wanapata kwa siku chache. Wanaita hiyo voter suppression. Chanzo?
[BUZZER]
FACTCHEKA: Hii haijathibitishwa. Data ya umma haionyeshi ni ukweli, na pia haionyeshi ni uongo.
FACTCHEKA: Serikali inasema hakuna delays. Data rasmi ya KNBS mpaka 2024: kwa hizo kaunti, vijana waliomba ID kama tu wale wa kaunti za nyumbani za Rais Rift Valley, ID zilitengenezwa kwa rate moja, na zaidi zilichukuliwa. Lakini hiyo data inaishia 2024, na malalamiko ni ya mwaka huu.
FACTCHEKA: Lakini kwa ku-register kama wapiga kura, Rift Valley iko mbele. Ingawa Nyanza nayo iko juu hivyo hivyo, na Nyeri, Kirinyaga, Murang'a na Kisii ziko karibu. So pengo halifuati siasa straight.
FACTCHEKA: Kitu itamaliza hii story ni ID huchukua muda gani kila kaunti. Hiyo data haiko public. The·lu·thi inaiitisha, na tutakuletea jibu. Wewe, collect ID yako, na u-register: kuanzia tarehe kumi na moja January, ma-team za IEBC watakuwa wakizunguka ma-ward. Jua siku watafika kwa yako.$ep$
where number = 1 and status = 'ready' and script_en is distinct from $ep$TITLE: Why are young people not registering?
## INTRO
CHANZO: Sasa wasee! Welcome to Chanzo?, Episode One. And today, we are breaking our own rules.
CHANZO: Usually we check a few claims and move on. Today we take one big question and follow the evidence all the way: why are young people not registering to vote?
FACTCHEKA: It is the question of 2027, Chanzo. In 2024, young people filled the streets over the Finance Bill. Many of them said: next time, we settle it at the ballot.
CHANZO: Tuko kadi! But a vote needs a voter's card, and a voter's card needs an ID. So where are the young voters?
FACTCHEKA: Today we check two claims you hear everywhere. One: young people don't care. Two: IDs are being held back on purpose. And we tell you what to do before Monday, the eleventh of January, when registration comes to your ward.
## THE NUMBERS
CHANZO: FactCheka, start us off. How many young people are on the register?
FACTCHEKA: IEBC's register had twenty-five point four million voters on the eighth of December, up from twenty-two point one million at the last election.
FACTCHEKA: By our estimate from IEBC and census figures, only about fifty-five in every hundred Kenyans aged eighteen to thirty-five are registered. Among older adults, nearly everyone is.
FACTCHEKA: TIFA's June survey found the same gap. Fifty-seven percent of eighteen to twenty-four-year-olds said they were registered, against ninety-seven percent of those aged forty-five and above.
CHANZO: Almost half of the youngest voters, missing. That's a lot of empty seats at the table.
FACTCHEKA: And it is a big generation. A Nation analysis of census data says more than fourteen million Gen Z Kenyans will be old enough to vote in 2027.
## CLAIM 1
CHANZO: First claim. You hear it in every barbershop: "Young people don't care about voting. They tweet, they protest, but they won't register." Chanzo?
[BUZZER]
FACTCHEKA: Misleading. Some young people are not interested, but most of those who are not registered give a different reason.
FACTCHEKA: In TIFA's June survey, half of unregistered eighteen to twenty-four-year-olds said the main reason was that they had no ID or other documents. Fewer than one in five said they were not interested.
FACTCHEKA: A small survey by Africa Uncensored in Mathare found that three in every four young people meant to vote, but only about one in three was registered.
FACTCHEKA: So for many, the problem is not the will to vote. It is the paperwork that comes first. If you don't have an ID yet, start there today.
CHANZO: Not apathy. Paperwork. Noted!
## WHERE THE ID ROAD BREAKS
CHANZO: So let's follow the paperwork. FactCheka, are IDs harder to get now?
FACTCHEKA: In some ways, easier. First-time IDs are now free, and in February 2025 the government ended the extra vetting that border communities faced for decades.
FACTCHEKA: KNBS counted one point five million ID applications in 2025, the most in five years. The State Department says new IDs now take about ten days.
CHANZO: Then why do so many young people still say: no ID?
FACTCHEKA: One reason: many cards are printed and never picked up. In November, five hundred and fifty-seven thousand, nine hundred and thirty IDs were waiting at registration offices. Nearly four hundred thousand of them had waited for more than ten years.
FACTCHEKA: In Kisumu, the county's registration shortfall this year was blamed on uncollected IDs among eighteen to twenty-two-year-olds.
CHANZO: Wasee, your ID could be sitting in a drawer with your name on it!
FACTCHEKA: And the north? More IDs are being applied for there. Between 2022 and 2024, applications more than doubled in Wajir and nearly doubled in Garissa, while they fell across the country.
FACTCHEKA: But collection lags. Garissa collected fewer than half of the IDs produced for it in those four years. And adults of every age in the north are still far less likely to be registered than elsewhere. That gap was built over many years, and one change of rules will not close it overnight.
## CLAIM 2
CHANZO: Now the big one. Opposition leaders say the government is delaying IDs for young people in Mount Kenya, Western, Kisii, Ukambani and Nairobi, while parts of the Rift Valley get theirs in days. They call it voter suppression. Chanzo?
[BUZZER]
FACTCHEKA: Not yet verified. The public data does not prove it, and it does not rule it out.
FACTCHEKA: The government says there are no delays. The ruling party says the differences reflect how many people in each county were already registered.
FACTCHEKA: Here is what official KNBS figures show, up to 2024. In the counties named, young people applied for IDs at least as often as in the President's Rift Valley home counties. Their applications became cards at the same rate, and more of those cards were collected.
FACTCHEKA: But those figures end in 2024, and the complaints are about this year.
FACTCHEKA: Voter registration is different. Since 2022, the Rift Valley core has signed up about forty-two in every hundred adults who were not registered. In the counties named, about twenty-eight.
FACTCHEKA: But Nyanza did as well as the Rift. Nyeri, Kirinyaga, Murang'a and Kisii came close, and Uasin Gishu is behind them. So the gap does not follow political lines neatly.
FACTCHEKA: What would settle it is this year's figures: how long IDs take in each county, month by month. That data is not public. The·lu·thi is asking the State Department for it under the Access to Information Act, and we will bring you the answer.
CHANZO: A real gap. An unproven reason. Noted, and we're watching.
## DEBATE
CHANZO: So what explains the gap? Let's lay out what different people argue. No verdict.
FACTCHEKA: Opposition leaders argue it is deliberate: slow IDs and slow registration where the government is unpopular.
FACTCHEKA: The government and the ruling party argue it is about numbers: some counties were already well registered, others had more room to grow, and mobilisation differs from place to place.
FACTCHEKA: Others point to how Kenyans register. Many young people register at their rural home, not where they live in town. That makes Nairobi and Kiambu look lower than they really are.
FACTCHEKA: And young people themselves talk about distance, fares, offices that close before work ends, and not knowing when registration is on.
CHANZO: Many explanations. The data will tell us more. Until then, the best answer to a gap is to close it.
## WHAT YOU CAN DO
CHANZO: FactCheka, give the people the plan.
FACTCHEKA: One. If you applied for an ID, go and collect it. Ask at your chief's office or your registration office.
FACTCHEKA: Two. If you don't have an ID, apply now. First-time IDs are free.
FACTCHEKA: Three. From Monday, the eleventh of January, to the ninth of February, IEBC registration teams move from ward to ward. Find out when they will be in yours, and don't miss it. Take your ID or passport. It takes a few minutes.
FACTCHEKA: Four. If you face a delay, note where, when, and what you were told, and send it to us. We will check it, wherever it happens.
CHANZO: And bring a friend. Registration is a group project!
## OUTRO
CHANZO: Today's sources: IEBC, KNBS, TIFA Research, Africa Uncensored, the State Department for Immigration, and reporting by the Nation, The Standard and The Star. Thank you to them. The links are in KuraMaisha.
CHANZO: That's Chanzo?. 2027 starts at the registration desk.
CHANZO: Heard something about IDs or registration? Don't just forward it. Ask: Chanzo? Who says so?
CHANZO: Then send it to us, in the Chanzo? tab in KuraMaisha, as a voice note or in writing.
FACTCHEKA: And we will find out.
CHANZO: See you next Friday. Tuonane!$ep$;
-- Keep the automatic numbering after 1, so the next weekly episode is 2.
select setval(pg_get_serial_sequence('chanzo_episodes', 'number'), (select max(number) from chanzo_episodes));
-- Put the matching debate question on the desk, so KuraMaisha shows it under "On the desk this week".
update chanzo_desk set status = 'picked', picked_by = 'editors', picked_at = now() where id = '65163a123a12a94b5f9bf9cb' and status = 'suggested';
