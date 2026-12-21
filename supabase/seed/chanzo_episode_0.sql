-- Chanzo? Episode 0: the introduction (what the show tackles and the release timetable).
-- Run once in the Supabase SQL Editor. It appears in the admin app under Chanzo → Episodes as "Script ready to check".
-- Then: Approve script → Voice it → listen → Publish in KuraMaisha. That tests the whole chain.
-- The scripts are also kept in data/chanzo/episode-0-en.txt and episode-0-sw.txt. The Sheng clip is added by
-- chanzo_episode_0_sheng.sql, after the Sheng clips migration.
insert into chanzo_episodes (number, status, title_en, title_sw, claims, script_en, script_sw)
overriding system value
select 0, 'ready', $t$Meet Chanzo?, your weekly check on election claims$t$, $t$Tunakuletea Chanzo?, ukaguzi wako wa kila wiki wa madai ya uchaguzi$t$, $j$[{"id": null, "claim": "An Infotrak opinion poll put one aspirant far ahead in the 2027 race for Nyandarua woman representative.", "verdict": "FALSE", "evidence": "Infotrak's own poll verification tool flagged the graphic as fake, and Africa Check found no record of the poll. Before sharing a poll, look for it on the pollster's own website or official pages.", "evidence_url": "https://africacheck.org/fact-checks/meta-programme-fact-checks/kenya-poll-showing-wanjiru-wachira-leading-nyandarua-woman", "claim_sw": "Kura ya maoni ya Infotrak ilimweka mgombea mmoja mbele sana katika kinyang'anyiro cha 2027 cha mwakilishi wa wanawake wa Nyandarua.", "evidence_sw": "Huduma ya Infotrak ya kuhakiki kura za maoni ilionyesha kuwa picha hiyo ni bandia, na Africa Check haikupata rekodi ya kura hiyo. Kabla ya kusambaza kura ya maoni, itafute kwenye tovuti au kurasa rasmi za kampuni iliyoifanya."}]$j$::jsonb, $ep$TITLE: Meet Chanzo?, your weekly check on election claims
## INTRO
CHANZO: Sasa wasee! Karibu Chanzo?, the show that asks one question about every election claim: who says so?
CHANZO: I'm Chanzo, your host. Every week I bring you what people are saying about the 2027 election, on WhatsApp, TikTok and X, in the matatu and at the base.
CHANZO: And with me is the one who checks it all. Miss FactCheka, karibu.
FACTCHEKA: Thank you, Chanzo. My job is simple. You bring the claim. I bring the evidence.
CHANZO: This is Episode Zero. Today we tell you what this show is, what we will tackle between now and August, and when to listen. And yes, we will check one claim, just to show you how it works.
## WHAT WE WILL TACKLE
CHANZO: So FactCheka, the election is on Tuesday, the tenth of August, 2027. What kind of claims are we going to check?
FACTCHEKA: Five kinds. First, claims about registering and voting. Where to register, what you need, and when. Wrong information here can stop you from voting at all.
FACTCHEKA: Second, fake documents and fake news. Doctored newspaper front pages, fake memos, and fake opinion polls carrying a real pollster's logo.
FACTCHEKA: Third, videos and audio edited with AI. Real faces, fake words.
FACTCHEKA: Fourth, claims about women and young people who want to run for office. Who can run, what it takes, and the stories told to push them out of the race.
FACTCHEKA: And fifth, claims about the count. Results, forms, and who has won, before anyone has.
CHANZO: And we don't take sides.
FACTCHEKA: Never. We rate claims, not people. A false claim is false whichever party it helps. And we will never tell you who to vote for.
CHANZO: Sometimes we will also take a question people are debating, from a public show or podcast, and lay out the different sides fairly. No verdict on those. Just the facts around them.
## HOW IT WORKS
CHANZO: So how does a claim get on the show? That part is you.
CHANZO: Open KuraMaisha, go to the Chanzo? tab, and send us what you heard. Record a voice note of up to one minute, in English, Kiswahili or Sheng, or type it.
FACTCHEKA: Your voice is never played on air. We read what you said, and the recording is deleted after thirty days.
CHANZO: Then the desk gets to work.
FACTCHEKA: Our editors pick the claims, find the evidence, and decide every verdict. AI helps with the first draft, and gives us our voices. But a person checks every word before you hear it.
CHANZO: Let's show them how it sounds. One real claim, already checked.
## CLAIM 1
CHANZO: In December, a graphic went round on Facebook. It said an Infotrak opinion poll put one aspirant far ahead in the 2027 race for Nyandarua woman representative. Sixty-eight percent! Chanzo?
[BUZZER]
FACTCHEKA: False. That poll is fake.
FACTCHEKA: Infotrak's own poll verification tool flagged the graphic as fake, and the fact-checkers at Africa Check found no record of the poll.
FACTCHEKA: Fake polls with real pollsters' logos are common before elections. They try to make one person look unbeatable, so that others give up.
FACTCHEKA: Before you share a poll, look for it on the pollster's own website or official pages. If it isn't there, don't pass it on.
CHANZO: Fake poll, real logo. Noted!
## TIMETABLE
CHANZO: Now, when do you listen? FactCheka, the timetable.
FACTCHEKA: A new episode every Friday morning, here in KuraMaisha, starting on Friday the eighth of January.
FACTCHEKA: Send us your claims by Tuesday to make that Friday's show.
CHANZO: Why the eighth?
FACTCHEKA: Because on the eleventh of January, IEBC starts the second phase of voter registration. It runs until the ninth of February, and this time the registration teams come to the wards. Expect rumours. We will be checking them.
FACTCHEKA: From February to May, we follow the party primaries. Parties must finish them by the ninth of May.
FACTCHEKA: Candidates register with IEBC from the twenty-ninth of May to the eleventh of June. Official campaigns begin once candidates are registered, and not before the twenty-ninth of May.
CHANZO: And campaigns mean claims. Plenty of them.
FACTCHEKA: So during the campaign, until the seventh of August, we come twice a week, on Tuesdays and Fridays.
FACTCHEKA: In election week, a short bulletin every day. And after the vote, we stay with you every Friday, through the results and any court cases.
CHANZO: Every episode also comes as short clips, one for each claim, ready for your WhatsApp groups. Share the facts, not the fakes.
## OUTRO
CHANZO: That's Chanzo?. Heard something about the election? Don't just forward it. Ask: Chanzo? Who says so?
CHANZO: Then send it to us, in the Chanzo? tab in KuraMaisha, as a voice note or in writing.
FACTCHEKA: And we will find out.
CHANZO: See you on Friday, the eighth of January. Tuonane!$ep$, $ep$TITLE: Tunakuletea Chanzo?, ukaguzi wako wa kila wiki wa madai ya uchaguzi
## INTRO
CHANZO: Sasa wasee! Karibuni Chanzo?, kipindi kinachouliza swali moja kuhusu kila dai la uchaguzi: nani kasema?
CHANZO: Mimi ni Chanzo, mtangazaji wenu. Kila wiki nitawaletea yale watu wanasema kuhusu uchaguzi wa 2027, kwenye WhatsApp, TikTok na X, kwenye matatu na kwenye base.
CHANZO: Na niko na yule anayeyakagua yote. Miss FactCheka, karibu.
FACTCHEKA: Asante, Chanzo. Kazi yangu ni rahisi. Wewe unaleta dai. Mimi naleta ushahidi.
CHANZO: Hiki ni Kipindi Sifuri. Leo tunawaeleza kipindi hiki ni nini, tutashughulikia nini kati ya sasa na Agosti, na lini mtusikilize. Na ndiyo, tutakagua dai moja, ili kuwaonyesha jinsi tunavyofanya kazi.
## TUTAKACHOSHUGHULIKIA
CHANZO: Basi FactCheka, uchaguzi ni Jumanne, tarehe kumi Agosti, mwaka 2027. Tutakagua madai ya aina gani?
FACTCHEKA: Aina tano. Kwanza, madai kuhusu kujiandikisha na kupiga kura. Wapi pa kujiandikisha, unahitaji nini, na lini. Habari potofu hapa zinaweza kukuzuia kupiga kura kabisa.
FACTCHEKA: Pili, nyaraka bandia na habari za uongo. Kurasa za mbele za magazeti zilizoghushiwa, memo bandia, na kura za maoni bandia zenye nembo ya kampuni halisi.
FACTCHEKA: Tatu, video na sauti zilizohaririwa kwa AI. Nyuso halisi, maneno bandia.
FACTCHEKA: Nne, madai kuhusu wanawake na vijana wanaotaka kugombea. Nani anaweza kugombea, inahitaji nini, na hadithi zinazosimuliwa ili kuwatoa kwenye kinyang'anyiro.
FACTCHEKA: Na tano, madai kuhusu kuhesabu kura. Matokeo, fomu, na nani ameshinda, kabla mtu yeyote hajashinda.
CHANZO: Na hatuegemei upande wowote.
FACTCHEKA: Kamwe. Tunapima madai, si watu. Dai la uongo ni la uongo, hata likisaidia chama chochote. Na hatutawahi kukuambia umpigie nani kura.
CHANZO: Mara nyingine pia tutachukua swali ambalo watu wanajadili, kutoka kwa kipindi au podcast ya umma, na kueleza pande zote kwa haki. Hapo hakuna uamuzi. Ni ukweli unaozunguka swali hilo tu.
## JINSI INAVYOFANYA KAZI
CHANZO: Sasa, dai linafikaje kwenye kipindi? Hapo ni wewe.
CHANZO: Fungua KuraMaisha, nenda kwenye sehemu ya Chanzo?, na utume ulichosikia. Rekodi ujumbe wa sauti wa hadi dakika moja, kwa Kiingereza, Kiswahili au Sheng, au uandike.
FACTCHEKA: Sauti yako haichezwi hewani kamwe. Tunasoma ulichosema, na rekodi hufutwa baada ya siku thelathini.
CHANZO: Kisha dawati linaanza kazi.
FACTCHEKA: Wahariri wetu huchagua madai, hutafuta ushahidi, na huamua kila uamuzi. AI inatusaidia kuandaa rasimu ya kwanza, na inatupa sauti zetu. Lakini mtu hukagua kila neno kabla hujalisikia.
CHANZO: Tuwaonyeshe jinsi inavyosikika. Dai moja halisi, ambalo tayari limekaguliwa.
## CLAIM 1
CHANZO: Mwezi Desemba, picha moja ilisambaa Facebook. Ilidai kuwa kura ya maoni ya Infotrak ilimweka mgombea mmoja mbele sana katika kinyang'anyiro cha 2027 cha mwakilishi wa wanawake wa Nyandarua. Asilimia sitini na nane! Chanzo?
[BUZZER]
FACTCHEKA: Si kweli. Kura hiyo ni bandia.
FACTCHEKA: Huduma ya Infotrak yenyewe ya kuhakiki kura za maoni ilionyesha kuwa picha hiyo ni bandia, na wakaguzi wa ukweli wa Africa Check hawakupata rekodi yoyote ya kura hiyo.
FACTCHEKA: Kura bandia zenye nembo za kampuni halisi ni za kawaida kabla ya uchaguzi. Zinajaribu kumfanya mtu mmoja aonekane hashindiki, ili wengine wakate tamaa.
FACTCHEKA: Kabla ya kusambaza kura ya maoni, itafute kwenye tovuti au kurasa rasmi za kampuni iliyoifanya. Kama haipo huko, usiisambaze.
CHANZO: Kura bandia, nembo halisi. Tumesikia!
## RATIBA
CHANZO: Sasa, mtusikilize lini? FactCheka, ratiba.
FACTCHEKA: Kipindi kipya kila Ijumaa asubuhi, hapa KuraMaisha, kuanzia Ijumaa tarehe nane Januari.
FACTCHEKA: Tutumie madai yako kufikia Jumanne ili yaingie kwenye kipindi cha Ijumaa hiyo.
CHANZO: Kwa nini tarehe nane?
FACTCHEKA: Kwa sababu tarehe kumi na moja Januari, IEBC inaanza awamu ya pili ya usajili wa wapiga kura. Itaendelea hadi tarehe tisa Februari, na safari hii timu za usajili zinakuja hadi kwenye wadi. Tarajia uvumi. Tutaukagua.
FACTCHEKA: Kuanzia Februari hadi Mei, tunafuatilia kura za mchujo za vyama. Vyama lazima vimalize kufikia tarehe tisa Mei.
FACTCHEKA: Wagombea wanajisajili na IEBC kuanzia tarehe ishirini na tisa Mei hadi tarehe kumi na moja Juni. Kampeni rasmi zinaanza wagombea wakishasajiliwa, na si kabla ya tarehe ishirini na tisa Mei.
CHANZO: Na kampeni zikija, madai yanakuja. Mengi tu!
FACTCHEKA: Kwa hiyo wakati wa kampeni, hadi tarehe saba Agosti, tutakuja mara mbili kwa wiki, Jumanne na Ijumaa.
FACTCHEKA: Wiki ya uchaguzi, taarifa fupi kila siku. Na baada ya kura, tutakuwa nawe kila Ijumaa, wakati wa matokeo na kesi zozote mahakamani.
CHANZO: Kila kipindi pia kinakuja na vipande vifupi, kimoja kwa kila dai, tayari kwa makundi yako ya WhatsApp. Sambaza ukweli, si uongo.
## OUTRO
CHANZO: Hiyo ndiyo Chanzo?. Umesikia jambo kuhusu uchaguzi? Usilisambaze tu. Uliza: Chanzo? Nani kasema?
CHANZO: Kisha tutumie, kwenye sehemu ya Chanzo? katika KuraMaisha, kwa ujumbe wa sauti au kwa maandishi.
FACTCHEKA: Na sisi tutachunguza.
CHANZO: Tukutane Ijumaa, tarehe nane Januari. Kwaherini!$ep$
where not exists (select 1 from chanzo_episodes where number = 0);
