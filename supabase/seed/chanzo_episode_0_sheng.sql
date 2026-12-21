-- Chanzo? Episode 0: add its Sheng clip script (run after chanzo_episode_0.sql and the Sheng clips migration).
-- If Episode 0 was already voiced, press "Voice again" in the admin app to make the Sheng clip.
update chanzo_episodes set script_sheng = $sh$## CLAIM 1
CHANZO: Wasee, December kuna picha ilikuwa inazunguka Facebook. Ilikuwa inasema eti poll ya Infotrak imeonyesha aspirant mmoja yuko mbele sana kwa race ya 2027 ya Woman Rep wa Nyandarua. Sixty-eight percent! Chanzo?
[BUZZER]
FACTCHEKA: Hiyo si ukweli. Hiyo poll ni fake.
FACTCHEKA: Infotrak wenyewe wako na tool ya kuverify polls, na ilionyesha hiyo picha ni fake. Na ma-fact-checkers wa Africa Check hawakupata record yoyote ya hiyo poll.
FACTCHEKA: Hizi fake polls zenye logo za kampuni za ukweli huwa mob sana kabla ya election. Zinataka kuonyesha mtu mmoja hawezi shindwa, ndio wengine wakate tamaa.
FACTCHEKA: Kabla u-share poll, icheck kwa website ama page rasmi ya hiyo kampuni. Kama haiko huko, usiiforward.$sh$ where number = 0;
