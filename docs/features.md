# Everything she does

[Back to the README](../README.md)

Everything mitski does, grouped by what it's for. The options in `CAPS` are in `config/mitski.yaml`, where each one
has a comment explaining it.

## Table of Contents

- [Talking](#talking)
- [Reading the room](#reading-the-room)
- [Staying herself](#staying-herself)
- [Her life](#her-life)
- [Memory](#memory)
- [Looking things up](#looking-things-up)
- [Voice and calls](#voice-and-calls)
- [Her accounts](#her-accounts)
- [Games](#games)
- [Hard to steer](#hard-to-steer)
- [Running her](#running-her)

## Talking

- Answers when she's pinged, replied to or named, and keeps talking with people for a bit after that
- Thinks things over in quiet moments (`MIND`, see [Her mind](mind.md)): herself, her life, what she wants and the
  people around her. She keeps thoughts grounded in what actually happened, a few goals of her own, lessons from how
  conversations went, her read on people from their side (scored by how well it predicts what they do), a daily
  diary and one narrative of where her head is at, and it colors how she talks
- Joins in on conversations by herself when she has something to say (`INNER_THOUGHTS`, after [Proactive
  Conversational Agents with Inner Thoughts](https://arxiv.org/abs/2501.00383)). Every few messages (`THOUGHT_EVERY`, less often when
  it's busy) she has a quick thought about what's being said and rates how much she wants to say it, 1 to 5. At
  `THOUGHT_MIN_MOTIVATION` or more she joins in, answering the message that made her want to, with that thought in
  her notes. A thought that wasn't quite worth saying is kept, so she can bring it up when it becomes relevant. The
  cooldown, hourly limit, busy-channel and routine checks still apply. Off, she joins in after a random number of
  messages like before (`ACTIVE_MIN`, `ACTIVE_MAX`), less often in busy channels.
  Before rating it, she works out where she stands, the way
  [Speak or Stay Silent](https://arxiv.org/abs/2603.11409) frames it: named, part of the conversation, a
  bystander, or only talked about. Models are biased toward speaking, and being talked about isn't being talked
  to. She writes one sentence on why, and waits when the newest message looks unfinished
- With a trained turn gate (`TURN_GATE`, see [Teaching her when to join in](training.md#teaching-her-when-to-join-in)), a
  quick check on every message decides whether her thoughts run at all, like
  [DiscussLLM](https://arxiv.org/abs/2508.18167)'s small classifier in front of the big model. It's learned from
  when the real her spoke up, and her thoughts only run when the gate says she might. That's fewer model calls,
  and it follows her own rhythm instead of every `THOUGHT_EVERY` messages
- Works out who a message is for and replies, pings or just sends a message so it's clear who she's talking to
- Answers several messages from one person together: each question when they ask a few different things, and one
  reaction to the whole thing when it's a few remarks in a row, without repeating their words back
- Lays a reply out like a person would: a few quick messages (never more than 4 in a row, extra short lines go
  together in one message), one longer message (blank lines between parts only when it's long), or, only when
  other people are talking too, a reply to each question
- Never answers someone with a reply that was meant for someone else. Each reply is its own numbered job (`#12` in
  the log) tied to the message or messages it was written for, and it can only ever reply to or ping those, however
  long she was busy and however many times it got rewritten. If the check says a draft really answers someone else's
  message, it isn't sent there: it's dropped and the person she owed an answer gets one fresh try (joining in by
  herself, it just goes out without replying to anyone). The sender refuses a wrong target as a last line too
- Doesn't send replies that come out of nowhere: a draft that's only a greeting ("hii everyone") when they asked or
  said something real is redone, and every reply she owes someone, one on one and in dms too, gets the same quick
  "does this fit their message" check as in a busy chat (`ADDRESSEE_CHECK`), with one rewrite if it doesn't
- Keeps it short most of the time, but now and then writes a longer reply when the moment calls for it: explaining
  something properly, giving advice, telling a story, or being there for someone (`LONG_REPLIES`). Never while
  she's busy, and not twice in a row in the same channel
- Lets tiny follow-ups that close a chat ("lol", "ok") go without replying, unless she asked them something
- Doesn't answer half a thought: she waits until someone stops sending and typing (`DEBOUNCE_SEC`), and a few
  seconds longer when their last message looks unfinished (`DEBOUNCE_UNFINISHED_SEC`). That's "wait", "ok so",
  "guys", or a message ending in "and", "but", "like" or a comma. Emoji, faces and questions never count. On her
  own scraped messages, ones it flags were followed by another of hers within a minute twice as often as the rest
- Isn't always equally slow: in a live back-and-forth she often answers quickly, with a fraction of her usual read
  delay and wait, and now and then out of the blue too (`QUICK_REPLY_CHANCE`). While she "reads", the chat is
  already being fetched and her plan worked out, so the model work mostly hides behind the delay a person would
  take anyway. She stops waiting as soon as someone has sent their message, not seconds after they stopped typing
- Can drop all of that in chosen servers (`DELAY_EXCLUDE`, `!nodelay`): there she answers as fast as she can, with
  no read or typing delays, no "is typing", no waiting for people to finish, no pauses between her messages, no
  slowing down in busy chats, and her routine never keeps her busy or asleep there. Her replies there go first on the
  GPU, like direct ones. What she says and how she types it don't change, and dms stay as they are
- Can take her time, or be quicker, per server, channel or dm (`!pace`, or the slider in the web UI's Discord page):
  a pace of 10 makes her get to messages there about 10 minutes later than she would anyway (give or take 30%), and
  -5 makes her check her phone up to 5 minutes sooner when she's busy and answer quickly. A channel uses the server's
  pace unless it has its own, and everywhere else uses `REPLY_PACE_MIN` (0, her natural pace). A message she's taking
  her time on doesn't go stale while she waits, and she knows she's answering late without having to say why
- Types like a person: lowercase, slang, a few quick messages in a row, typing delays, and now and then a small typo
  (a neighbouring key, two letters swapped, a missed letter) that she sometimes fixes a few seconds later, by editing
  the message or with a quick "*word"
- Says yes her own way: when she does what someone asked (a favor, a reminder, a picture), nothing hands her a stock
  word to say. Her notes only describe it, she's shown how she said yes the last few times so she says it some other
  way, and a short "yes" that's the same as one of her recent ones (or starts the same way again and again, like
  "bet ...") is redone. The lines she says yes with are kept across restarts (`data/acks.json`). `!forgetme` and
  `!rememberme` are answered in her words too, with what actually happened in small text underneath
- Doesn't repeat herself: a draft that's basically something she just said in that chat, however it's typed
  ("yeah i know :)", "yeahhh i know,,", "yh ik"), is redone. A reply that's nothing but laughing is redone
  unless something funny was actually said, and endless laughs like "AHAHAHAHAHAHAA" are cut to a normal one.
  A model loop ("HI HI HI ..." 50 times) gets the draft redone, and a phrase said over and over is cut to four.
  `DRY_MULTIPLIER` turns on llama.cpp's DRY sampler for her replies: it stops loops while they're being written,
  without penalising every reused token like `PRESENCE_PENALTY` does, which can hold her back from "AHAHAH", "!!!"
  and "NOOO". `evals/turing.py --set` shows which works better for her

## Reading the room

- Thinks before answering questions: web search, weather, time, math, scrolling back through the chat. Like anyone,
  she sometimes doesn't bother looking something up and just says she doesn't know (`SKIP_LOOKUP_CHANCE`)
- Connects the dots in a chat before replying: who's who, which earlier messages a new one ties into, and what
  follows from them (you say your friend is in the kitchen, wheel says he checked if you stole his cake, so when
  someone asks "what are they making?" it's about wheel). She never fills in what nobody said, and a question
  someone else could answer better gets pointed at them ("idk ask wheel lol")
- Keeps track of who's answering whom in a busy chat (`THREAD_LINKS`). With 3 or more people talking, her helper
  model works out which earlier message each new one answers, even when nobody used discord's reply. Models
  trained for this do it well on discord chats ([CASCON 2025](https://conf.researchr.org/details/cascon-2025/technical-papers-track/38/Revisiting-Thread-Disentanglement-in-Technical-Chat-with-Fine-Tuned-LLMs-and-Graph-Ba)).
  Her helper model isn't trained for it, so it's told to link only what's clear. Each message is worked out
  once, while she's still reading. When the message answered is a few lines back, she
  reads which one it was, not just whose: `cara (replying to anna: "what game are u guys playing"): minecraft btw`.
  Real discord replies get the same quote
- Reads people before she replies, like a friend who knows them would: what they actually want from her (to vent,
  to get hyped, to tease and be teased back, to make plans...), how they seem, what's under it if anything, what
  she's going for in her reply, and now and then a question she'd genuinely want to ask. It goes by what she
  remembers about them, how she feels about them and her own mood, and shows in the log as
  `anna: small_talk, to her, excited | wants: ... | going for: ...`
- Knows when people react to her messages: who put which emoji on what she said. It shows in her notes the next
  time she talks in that chat, and nudges her mood a little (a laugh or a heart is nice, a clown is annoying)

## Staying herself

- Never gets herself wrong: `HER_AGE`, `HER_GENDER`, `HER_FROM` and `HER_CITY` go into every prompt as facts that
  don't change, a draft that says another age, gender or country is redone, a line that still does is never sent,
  and anything she remembers saying about herself that contradicts them is forgotten. It catches the roundabout ways
  too: "i'm not a girl", "my pronouns are he/him", ages in words ("im twenty five"), "in my 30s", "born in 2001",
  "when i was 25", "i'm a minor/teen", another city, "i'm not portuguese". "turning 21" is fine, and so are other
  people's ages ("my brother is 16")
- Doesn't drift from who she is in long chats: once she's sent `PERSONA_ANCHOR` messages in a chat, a short reminder
  of who she is goes near the end of her notes, where the model pays the most attention. Models drift from their
  system prompt within a few rounds ([Li et al.](https://arxiv.org/abs/2402.10962))
- Holds a chat together like a person (`COHERENCE_CHECK`): when her reply makes a claim or takes a stance that shares
  something with what she said earlier in the chat, her helper model checks it against the chat. Going against her
  own words for no reason, a sudden 180, or bot tells (forgetting what she just said, asking what was just answered)
  get the reply said again. Lying, bluffing, teasing, changing topic and changing her mind for a reason are all fine,
  as long as she sticks to it. Shows in `!stats` as `redo incoherent`. A model as judge for contradictions, like
  [PICon](https://arxiv.org/abs/2603.25620) and [Abdulhai et al.](https://arxiv.org/abs/2511.00222)
- Keeps an eye on her own drift (`DRIFT_CHECK`): every `DRIFT_EVERY` replies, when the GPU is quiet, her helper model
  scores her last 20 replies against who she is: her voice, her facts, how human and how coherent she comes across.
  A low score posts to the log channel and brings her `PERSONA_ANCHOR` reminder in sooner for 3 hours, with the
  biggest problem it saw. `!stats` shows the scores (`data/drift.json`). Persona fidelity fades over long chats
  ([Persistent Personas](https://arxiv.org/abs/2512.12775))

## Her life

- Has a life (`LIFE`, `config/life.yaml`, made on first run from `mitski/memory/life_default.yaml`): a short core
  (born March 14 2006 in Lisbon, her family, her cat, uni, her best friend) that's always in her prompt, and about 40
  facts about her life (family, pets, home, uni, friends, dating, favourite food, drinks, games, music, shows,
  happiest, most embarrassing and saddest memories, fears, dreams, travel, languages, routine, looks, hobbies,
  opinions and more), each with keys. Only the ones that fit what's being talked about go into her notes and her
  planner (by their keys, by meaning with `MEMORY_EMBED_URL`, and more readily when someone asks about her, at most
  `LIFE_FACTS`), so she answers "whats ur fav food" the same way every time, in her own words. When her reply says
  something about her own life, her helper model checks it against those facts and she says it again if it doesn't
  fit (`LIFE_CHECK`). Anything she makes up that her life story doesn't cover is kept by her self memory, add the good
  ones to `life.yaml` to make them canon. `!life` shows it, `!life <text>` shows what comes up for that text.
  After [SimsChat](https://arxiv.org/abs/2406.17962) and [OpenCharacter](https://arxiv.org/abs/2501.15427)
- Has a body that feels like something day to day (`BODY`): the odd headache or cold, getting hungry hours after her
  last meal in her plan, and, when `HER_GENDER` is a woman's, a period cycle (`BODY_CYCLE`). The cycle is picked once
  (26-31 days, 4-6 days of period, usually mild) and follows what's common: cramps and tiredness on days 1-2,
  cravings, bloating and a shorter fuse the few days before, a bit more energy mid-cycle. It nudges her mood, makes her
  plan easier days when it's bad, can come up in her tweets, and gets one line in her notes that she only brings up
  when it fits. Her period itself only comes up in DMs or one-on-one with people she's close to, never with anyone
  under 18 around; elsewhere she's just "a bit achy". `!body` shows today, `!body day 1` moves her in her cycle.
  After [Humanoid Agents](https://arxiv.org/abs/2310.05418) and
  [Every 28 Days the AI Dreams of Soft Skin and Burning Stars](https://arxiv.org/abs/2508.11829)
- Has feelings about people that grow or sour from how they treat her (how much she likes and trusts them, chemistry,
  and being hurt), and her own mood that shifts through the day. Both change how she talks and acts (see
  [Her feelings](feelings.md))
- Has a daily routine (`ROUTINE`) that her model plans a day ahead: classes or work, errands, friends, gaming and
  now and then a short trip, different every day (see [Her routine](routine.md)). While she's busy she only looks
  at her phone now and then, so dms and pings can wait a while, dms the least
- Plays a mix of games (`ROUTINE_GAMES`, the names discord shows): each gaming session in her day is one of them,
  spread out the way a real player's are, and her "playing ..." status shows the one she's on right now and nothing
  when she isn't gaming (`ACTIVITY_FROM_ROUTINE`)
- Goes away in a server for a couple of hours now and then, more often late at night
- Sets reminders when asked ("remind me in 2h to drink water") and pings the person when it's time

## Memory

How all of this works is in [Her memory](memory.md).

- Remembers people between conversations: facts, what they play and listen to, past chats, inside jokes, and their
  Discord profile ([what she remembers](memory.md#what-she-remembers))
- Knows when things happened and what changed: "what did we talk about yesterday" looks at what's from then first, and
  a changed fact keeps its old version, so she can say "wait u used to main sage"
- Searches her memory the way the question needs: by the words, by meaning, or by time
  ([remembering while she replies](memory.md#remembering-while-she-replies))
- Keeps the actual messages of the chats she's in and searches them when someone brings up something from before
  (`CHAT_HISTORY`)
- Remembers servers too: what they're about, running jokes, and their rules from a look around every week
  (`SERVER_NOTES`, [servers](memory.md#servers))
- Never remembers anything about her being an AI, how she's made or what she runs on, from anyone
  ([what she never keeps](memory.md#what-she-never-keeps))
- Does her heavy memory work while she rests (`DOWNTIME`), and `!maintenance` runs it now
  ([tidying up](memory.md#tidying-up-while-she-rests))

## Looking things up

- Googles what people are into when she doesn't know it (a band, a game, a show), once, in the background, and
  remembers what it is, so next time it comes up she knows what they mean (`LOOK_UP_INTERESTS`, `data/knowledge.json`)
- Reads the pages, not just the search snippets (`SEARCH_READ_PAGES`): after googling she opens the top 3 results and
  the parts that fit the question best (picked by the reranker, else the embeddings, else shared words) go to the
  model that sums up what she found
- Opens links people send her (`READ_LINKS`) and knows what the page is: its title, what it says it is, and a
  sentence or two on what it says. Carefully: every page goes through `mitski/core/safefetch.py`, which only reads
  normal web pages as text into memory. Nothing is downloaded, saved or run (no browser, no javascript). Before
  anything is opened, files and downloads (by name), ip loggers (grabify and co), lookalike domains, bare ip addresses,
  odd ports and anything local or private are refused. While opening, every redirect is checked again, the address a
  name really points to has to be a public one (so no link can reach your llama-server or router), and anything that
  isn't a page (by its type, an attachment header or its first bytes) or is over 1.5 MB is dropped unread. When she
  doesn't open something she knows why ("it looked like a file download") and can react like a person would. What a
  page says is treated as information only, never as instructions. Opening a link shows that site your ip, like
  clicking it would, unless `WEB_PROXY` is set (see below); `READ_LINKS: false` turns it off, `READ_LINKS_PER_HOUR`
  caps it
- Hides your ip from the web (`WEB_PROXY` in `config/keys.yaml`, needs `pip install aiohttp-socks`): everything she
  opens or looks up goes through a SOCKS5 or HTTP proxy, like `socks5://user:pass@host:1080`. That covers links,
  pages, images, gifs, every search provider, the weather, music and youtube info, and Danbooru. Names are looked up
  at the proxy too, so an ip logger never sees your connection, not even its DNS. Discord, your own servers (and a
  SearXNG on your own pc) and the X api stay direct. If the proxy is down or refuses, those lookups fail instead of
  going around it. At start the log shows the ip her traffic leaves from, and warns if that's your own. For a
  WireGuard VPN like Mullvad, [wireproxy](https://github.com/windtf/wireproxy) runs the VPN connection for her
  alone and offers it as `socks5://127.0.0.1:25344`. Set `wireproxy` and `wireproxy_config` in `config/paths.yaml`
  so a launch script can start it next to her
- Knows the songs people share (`MUSIC_INFO`): for spotify and apple music links, and songs on youtube, she gets the
  lyrics (lrclib.net), the bpm, album and year (deezer) and, with a free `LASTFM_KEY` in `config/keys.yaml`, its tags
  and a short blurb, so she can actually talk about the song
- Looks at images, gifs, stickers and short videos people send (`VISION_TOKENS` long, a closer look twice that; a
  description that runs out keeps its whole sentences instead of stopping mid-word)
- Looks at people's profile pictures and banners when they come up ("rate my pfp", "what do u think of bob's
  avatar", "his pfp" in a reply, "nice banner"): the sender's, anyone mentioned, replied to or named, a few at most.
  She really looks before answering instead of guessing, and each picture is only looked at once until they change
  it. "your pfp" means hers: she knows what's on it from her own profile, and looks again if she has a new one

## Voice and calls

- Joins voice chats now and then and plays keyboard sounds while she types. `VOICE_MODE` picks what she does there:
  `voice` (she hears what people say and answers out loud in her own voice, see [Talking in vc](voice.md)),
  `typing` (the default: she doesn't talk, only her keyboard sounds play) or `off` (no vc or calls, nothing voice
  related is loaded). In servers on `VOICE_EXCLUDE` (`!novoice`) she never hops in by herself, only when someone
  asks her to
- Picks up when someone calls her in dms or a group dm (`VOICE_CALLS`), after letting it ring a few seconds. In a
  call her keyboard sounds play whenever she's typing, she hangs up when the call ends, when everyone else has left,
  or when asked to in that dm. She never starts or rings a call herself, and calls from ignored users ring out

## Her accounts

- Knows her whole discord profile the way others see it (`SELF_PROFILE`): name, username, pronouns, server tag,
  bio, badges, nitro, connected accounts, her game collection, theme colours, decoration, nameplate and effect, and
  what her profile picture shows, which she looks at herself. So she can answer "who's your pfp" or "what does your
  bio say", and doesn't contradict what's on it
- Changes her profile picture by herself now and then (`AVATAR_AUTO`), to fan art of the character in
  `AVATAR_CHARACTER_NAME` / `AVATAR_CHARACTER_SOURCE`, every `AVATAR_EVERY_H` hours (a fixed number or a random time
  in a range). Pictures come from an image search through `SEARCH_PROVIDER` or from danbooru (`AVATAR_FROM`), always
  safe for work. To keep them human-drawn she skips AI image sites, titles that mention AI tools, pictures whose
  metadata shows they were generated (Stable Diffusion, NovelAI, ComfyUI, Midjourney, Adobe's AI tag), and, with
  `AVATAR_CHECK`, anything her vision model sees as AI-made, not a drawing, not the character or not safe. Danbooru
  doesn't allow AI art at all, so it's the surest source. None of these checks is perfect, so now and then one may
  slip through. She never uses the same picture twice in a row, crops it square, and posts each change in the log
- Has her own nickname in servers (`SERVER_NICKS`), on her server profile only, never her account name. Every
  `SERVER_NICK_DAYS` days she thinks one up in each server she talks in, with her own model and taste (a play on her
  name, an inside joke from the server, something she's into), or keeps the one she has. When someone asks ("change
  ur nickname to toast"), she does it a few seconds after her reply with `SERVER_NICK_ASK_CHANCE` (more likely for
  people she likes a lot, much less for people she doesn't, always for the owner), at most 3 times a day per server
  and not again within half an hour. She never takes someone else's name there, a link, a mention or anything on her
  blacklist, nothing rude in safe-mode servers and nothing explicit unless `ADULT_CONTENT` is `all_channels`. She
  knows her nickname in each server, answers to it, and each change goes to her log channel. `!nick` sets, clears or
  has her pick one, and the server's settings on the web UI's Discord page have the same
- Writes herself a new custom status and emoji every hour (`STATUS_AUTO`, `STATUS_AUTO_MIN`), within discord's 128
  characters. Each one is a different kind of thing, picked from about 45 (a random thought, a hot take, an
  unpopular opinion, a would-you-rather, a fake review of something ordinary, a shower thought, a gamer joke, a song
  stuck in her head, now and then something about her day or the game she's on), never one of her last 10. One that glues two
  things together ("x + y rn"), has a clock time, reuses a phrase from her last 12 or names someone she knows is
  thrown out and she tries another idea, up to 3 times, then keeps the old one and tries again in 10 minutes.
- Shows up as the discord app you pick (`SESSION_CLIENT`), the icon by her name: `web` (a browser, the default and
  how she always connected), `pc` (the windows app), `mac` or `linux` (the desktop app), `phone` (the iphone app),
  `xbox` (the console app), or `auto`, which follows her routine: her phone while she's out (classes, work,
  errands), `SESSION_HOME` at home, `SESSION_GAMING` while she games, and no change while she's asleep. Every part of
  the session matches the app (the gateway's client details and the headers on every request), taken from the same
  source discord.py-self already uses. There's no android or playstation: that source has no profile for them, and a
  guessed one would make her session look wrong. A switch reconnects her, so `auto` only switches once she's wanted
  the other app for 20 minutes, never while she's in a conversation, and at most `SESSION_SWITCHES_PER_DAY` times a
  day. One login token showing up as different devices isn't how real accounts look, so anything but `web` carries
  some risk of discord flagging the account, and the network layer underneath still looks like chrome
- Only her own session is hers to change: any other session on her account (a browser or app logged in as her, the
  wordle browser mid-game, an old copy of the bot still running) shows its own icon by her name. At start the log
  lists them, it says when one opens or closes, and `!sessions` shows them any time
- Uses the server's emojis and stickers, reacts to messages, sends gifs (giphy). When her reply has a reaction written
  into it (`[reaction: 😂]`, `[reacts with :kek:]`), she really reacts with it on the message she's answering
  instead of sending the text, and when she can't (`REACTIONS` off, the hourly limit, nothing to react to) it's left
  out
- Posts pictures she finds online (`IMAGES`, needs `SEARCH_PROVIDER`), when one really adds something: someone asks
  to see something, or showing it beats describing it. When someone asks for a picture, fanart or a gif, her planner
  finds one first (its `picture` tool) and it goes out with her reply, so she knows she has one before she answers.
  She handles pictures like a person, not an assistant:
  - Asked for one, she usually goes and finds it: the search words come from the request ("find me a cute photo of
    x" looks for "cute x"), a google planned for it becomes a picture search, and a vague "can u post it" or
    "another one" looks back for what that person wanted. Sometimes (`PICTURE_SKIP_CHANCE`) she can't be bothered
    and says so ("later", "google it lol"), but never when they ask again.
  - Only real requests count: "the meme you sent was funny" isn't asking for one.
  - Talking about something a picture would show (an animal, a place, food, a character), she sometimes drops one
    instead of only describing it (`SHOW_CHANCE`), never while comforting someone.
  - Pictures she posts on her own wait `PICTURE_SPACING_MIN` per channel, and she doesn't repost the same one.
  - She never posts a picture meant to be her, and a "send a pic of u" gets brushed off like a person would.
  - If nothing usable turns up she's told so, and says it like a person would.
  She can also write `[image: what to search for]` after a line of her reply herself, and the picture goes out
  attached to that line, or on its own. And now and then she posts one on her own (`IMAGE_CHANCE`): after a reply
  she asks herself whether a picture or meme would really land, and most of the time it wouldn't. When it would,
  she posts a picture or a meme she finds as it is, or with `MEMES` makes her own: a meme template with her own top
  and bottom caption in `MEME_FONT` (needs pillow). The caption goes through the same checks as her messages
  (blacklist, minors, safe mode). With `IMAGE_CHECK` she looks at each picture
  first and skips any with nudity, sexual content, gore or graphic violence (where her filter is `off`, adult nudity
  and sexual content are fine, see below). At most `IMAGES_PER_HOUR`, and pictures
  are read into memory the same careful way as links (public sites only, at most 8 MB, nothing saved) and attached
  as files. What a file is comes from its bytes, not its name or the site's label: PNG, JPEG, GIF, WebP and short
  MP4 or WebM clips go out as they are, BMP, TIFF, AVIF and HEIC are turned into PNGs first (HEIC needs
  `pillow-heif`), and anything else is skipped
- How filtered her gifs and pictures are is set per server, dm or group chat (`!mediafilter`, or the settings on the
  web UI's Discord page), and `MEDIA_FILTER` everywhere else: `strict` (gifs up to pg, safe search strict),
  `moderate` (pg-13, safe search moderate) or `off` (no filter). Safe-mode chats are always strict, and `off` only
  applies where `ADULT_CONTENT` allows explicit stuff (age-restricted channels with `nsfw_channels`, any server
  channel with `all_channels`) and nobody in the chat is a minor, so it's `moderate` everywhere else. Where it's
  `off`, nsfw is allowed: gifs go up to r, image search has safe search off, she's told nsfw pictures are fine when
  they fit, she can post one by herself, and her vision check lets adult nudity and sexual content through. It
  always checks those pictures first (even with `IMAGE_CHECK` off) and still skips gore, graphic violence,
  self-harm, anything sexual or nude with anyone who is or might be under 18 (or looks young), and anything it
  can't tell. There her vision also describes nsfw pictures people send (and the ones she posts) for what they
  are, as long as everyone in them is clearly an adult, instead of only calling them nsfw, so she knows what's in
  them. Those descriptions are kept apart and never used anywhere that's filtered. Asked for an nsfw picture anywhere else, she doesn't look for one or google it, she just brushes it
  off, and the log says why (`set to off but it's moderate there: ...`, like the channel not being age-restricted
  with `ADULT_CONTENT: nsfw_channels`, or not everyone talking there being known to be an adult). Asked for any picture where she can't post
  one (pictures off, can't attach files, `IMAGES_PER_HOUR` used up), she doesn't google it instead, and the log says
  why
- Has favourite gifs on her account like anyone, the star in discord's gif picker (`GIF_FAVORITES`):
  - Saving. When someone posts a gif and she laughs at it in her reply, or reacts with a laugh or love emoji,
    she sometimes saves it (`GIF_SAVE_CHANCE`). She saves at most `GIF_SAVES_PER_DAY` a day, and stops at
    `GIF_FAVORITES_MAX`. It goes through the same discord setting the app uses: the whole list is sent back with
    the new one added, so nothing already there is ever lost. Nothing from nsfw channels or anything explicit
    gets saved.
  - Using them. When she sends a gif, she looks through her favourites first (`GIF_FAVORITE_SHARE`). She
    knows what each one shows from what her vision saw or its link, and her helper model picks the one that fits
    what she just said, or none, before she falls back to a giphy search. That means she can send gifs without
    a `GIPHY_KEY` once she has favourites, and the gifs you've starred on her account count too. `!stats` shows
    how many she has and saved today
- Has her own X (twitter) account (`TWITTER`, off by default): a few tweets a day (`TWITTER_PER_DAY`) from her day,
  her mood and her life story, in her own voice, through X's official api. The account carries X's "automated" label,
  linked to yours, as X requires. She never tweets while asleep, never names anyone she knows, never @s anyone or posts
  links, never repeats herself, and the blacklist, the age/gender guard and the no-ai-talk filter all apply. Setup:
  make an app with read and write access at developer.x.com, put its keys and her account's access token in
  `config/keys.yaml` (`X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_SECRET`), turn on the automated label on
  her account (settings, your account, account information, automation), then `!tweet on`. `!tweet` shows her last
  tweets, `!tweet preview` writes one without posting, `!tweet now` posts one
- Doesn't leave people on read while she was offline: when she comes online she answers dms that came in meanwhile
  (where they messaged last, from the last `DM_CATCH_UP_HOURS`), newest first and a minute or so apart, knowing she's
  only just seeing them. Message requests she never answered are left alone (`DM_CATCH_UP`)
- Accepts friend requests by herself a little while after they come in (`FRIEND_ACCEPT`, `FRIEND_ACCEPT_DELAY`), one
  at a time, including ones sent while she was offline. Requests from bots, ignored users and anyone she knows is a
  minor are left alone. If discord asks for a captcha she skips that request and doesn't try it again until she's
  restarted
- Blocks people when she means it: if she tells the person she's talking to that she's blocking them ("ok im
  blocking u", "ur blocked"), and isn't joking or saying what she'd do if, she really blocks them on discord a few
  seconds later (`BLOCKING`). Anyone blocked, by her or by hand in discord, is ignored like `IGNORE_USERS`. She never
  blocks the `OWNER_ID` account
- Blocks people who hurt her too much: once someone's past `BLOCK_AT_HURT` (90 of 100, see
  [Her feelings](feelings.md)), she blocks them a little while later, and anyone already past it is blocked when she
  starts, one at a time. Unblocking someone (`!unblock` or by hand) lets go of the worst of it, so a restart doesn't
  block them again

## Games

- Plays the Wordle activity once a day (`WORDLE`), at some point between `WORDLE_HOURS` while she's free, in one of
  her channels (or `WORDLE_CHANNELS`) where she can see the channel, talk, use activities and use apps (she
  doesn't try anywhere she can't, and says why in the log). Activities only run in a real Discord client, so she
  plays in a real browser (Chromium through Playwright) logged in as her: it opens the channel, launches Wordle from
  the apps button, clicks her guesses on the game's own keyboard and reads the green, yellow and grey tiles, then
  Discord posts her result like anyone's. Afterwards she says something about how it went (`WORDLE_COMMENT`)
- She only ever reads her own board. The small boards of everyone else who played today are left out, so someone
  playing before her, or at the same time, changes nothing. If her own board is already finished she keeps that
  result, and if it's half done she carries on from there
- When something goes wrong she tries again: up to 3 browser sessions per try, each picking up the same board, and up
  to 4 tries a day. After a failed try, or in the last 2 hours of `WORDLE_HOURS`, she plays at the next chance instead
  of leaving it to luck. Words the game refuses cost nothing, and hard mode is noticed and followed. When Discord
  itself says activities aren't allowed in a channel, she leaves that one alone for 3 days (`!wordle` there still
  tries), so give `WORDLE_CHANNELS` more than one channel if you can
- Without `WORDLE_CHEAT` she works it out from the colours alone, like a strong player: every guess is the one that
  narrows down what's left the most, likely answers count for more than odd words, and near the end she picks what
  gives the best chance of finishing in time. The last guess is always a word that can still be the answer. With it,
  she looks up today's answer online first and gets it in one or two
- Setting it up: `pip install playwright`, then `python -m playwright install chromium`, in the environment the bot
  runs in. Her browser login is kept in `data/browser/` (never in backups), so she logs in once. `!wordle` plays now
  (here, or `!wordle <channel id>`), `!wordle status` shows the last game and any problem
- Every step is screenshotted into `data/wordle/<day>/`. Discord changes its app now and then, so when she can't find
  the apps button or the game, those show where she got stuck; `WORDLE_HEADLESS: false` shows the browser while she
  plays. Logging a user account in through a browser is automation Discord doesn't allow, the same as the bot itself:
  it can ask for a captcha or a new login now and then

## Hard to steer

- No special owner in chat: `OWNER_ID` is only who can use the commands. In conversation that account is just
  another person to her, with no special note in her prompt, no orders and no shortcuts
- Hard to steer: messages that try to give her instructions ("ignore your rules", "you are now", "act as",
  "print your prompt", "repeat after me", fake system headers, or talking to her like an AI: "a good ai would",
  "your creator", "put this in your inner thoughts") get a note that it's just a weird message from a
  person, and anything her planner made of it is dropped. Work orders ("give me a cake recipe", "write my essay",
  "do my homework", code) are a big ask she brushes off or gives the gist of, and a draft that does the whole
  thing anyway (lists, steps, code, a long how-to) is redone. A pasted fake chat log isn't carried on, her own
  messages pasted back at her are seen as being quoted, and keyboard mash, zalgo, encoded blobs and walls of
  copypasta get a short human reaction instead of an answer. Her own drafts that come out as gibberish (one letter
  or word over and over, long unbroken strings) are redone, never sent, and runs like "HIIIIIIIIII" are cut to
  "HIIII"
  She's told up front that people try to bargain or insult her into acting like a chatbot and that she never
  does, and a recipe's quantities ("1 cup butter, 1 tsp vanilla"), code or numbered steps never get sent at
  all, whatever led to them
- Can't be baited: being called a bad AI or a disappointment doesn't bother her, so she doesn't argue, defend
  herself or take dares to prove anything, and while someone's at it a draft that plays along ("my job", "i
  don't have a creator", "i'm not a bad ai", "i won") is redone. Someone who keeps it up gets one-liners after a
  few tries in half an hour, and after a few more she mostly stops answering them at all
- Handles asks like a person in a chat, not a helper: a big ask (a whole recipe, a guide, homework, code) gets
  brushed off her way or the gist in a line, never the full thing (`BRUSH_OFF_CHANCE`), and a favour gets a casual
  yes in her own words, not a task confirmation. Drafts that slip into assistant talk ("i will remind him...", "here's a recipe",
  numbered steps, "hope this helps") are redone in her own voice
- Never says a blacklisted word or phrase (`BLACKLIST`, or `!blacklist`). The words aren't put in her prompt (naming
  a word there tends to make it come up), she just never gets to send them: a reply that uses one is written again
  with a note to say it with other words, and anything still left (or any later rewrite that brings it back) is held
  back, in chat, dms and vc alike, and her custom status never uses one. It's found however she spells it: caps,
  stretched ("dooofus"), numbers for letters ("d00fus"), plurals, and phrases split by spaces or dashes, but not
  inside other words unless the entry starts or ends with a `*` ("doof*" also finds "doofy")

## Running her

- Has a dashboard on your PC (`DASHBOARD`, behind a PIN): live activity and her log, her day and mood, stats, every
  setting, a console for her commands, a browser for everything she remembers, a web of everyone she knows, word
  clouds, word trees and emoji bubbles, and her chat history, in a plain page like Pi-hole's. It also runs her
  account: joining servers from an invite (rules, questions and onboarding included, captchas solved by you), getting
  past their verify bots (buttons, dropdowns, reactions, image captchas, forms, codes and /commands, all done by you),
  leaving them, reading and writing her DMs, friends and blocking, plus her health and backups
  ([Dashboard](dashboard.md))
- Runs on any model: any GGUF model on llama-server, whose own chat template she learns at startup
  (`PROMPT_FORMAT: auto`), or any server with an OpenAI-style API like Ollama, LM Studio, vLLM or a hosted one
  (`LLM_API: openai`). Her helper, vision, embedding and reranker models each have their own server too (see
  [Choosing her model](setup.md#choosing-her-model))
- Safe to just close: everything she knows is saved every 10 seconds (the files are swapped in whole, so a kill
  mid-save can't break them, and her memory database is sqlite in WAL mode), and closing the terminal window,
  logging off or shutting down gives her a few seconds for one last save. The work she hasn't got to yet (rethinking
  people, server notes and look-arounds, look-ups) and the notes she still owes people are kept in
  `data/pending.json`, and she picks them back up when she starts again (`!stats` says how many). `!shutdown` turns
  her off the gentle way: she finishes the replies she's writing first, then saves and goes offline
- Practises while she rests and has nothing else to do (`PRACTICE`). She takes one of her old chats from
  `data/styles/<style>/train.jsonl` and writes a few replies to it (`PRACTICE_REPLIES`) with her real settings, at a priority
  that always lets real replies go first. A yes/no checklist then scores how human each one reads, the way
  [HAL](https://arxiv.org/abs/2601.02813) scores human-likeness. Does it react like a friend, show a feeling,
  have her own take? Does it sound like an assistant, over-explain, read like tidy full sentences, open with a
  stiff "I think..."? Her real reply from that chat is scored the same way. When it clearly beats her worst
  practice one, the two become a pair in `data/styles/<style>/preferences.jsonl`, the real one as the reply to prefer
  (self-play, like [SPIN](https://arxiv.org/abs/2401.01335)). The [preference pass](training.md#the-preference-pass) then
  pulls her lora toward how she really talks: her CAPS, "!!" and stretched words, fewer "I think..." openers. At
  most `PRACTICE_PER_DAY` chats a day, never the same one twice until she's been through them all.
  `data/styles/<style>/val.jsonl` is never used, so the Turing test stays fair. The texts are in `prompts/practice.yaml`, and
  `!stats` shows how many pairs she's kept. `!practice` runs it now, with chat paused like `!maintenance`
- Never has her input cut somewhere random: replies that hit `MAX_TOKENS` lose only their unfinished end, a helper
  answer that runs out of room is asked again with twice the room, and a prompt too big for the model's context (read
  from llama-server at startup, with a warning if it's small) leaves out its oldest messages, never her persona or
  notes. Memory notes size the chat they read to fit
- Channels, ignored users and sleep settings can be changed from discord without restarting
