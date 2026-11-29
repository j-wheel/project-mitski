# mitski

mitski is a discord chatbot that runs on a user account and tries to act like a regular person in a server.
She hangs out in a few channels, talks to people, joins in on conversations by herself, remembers who people are
and sometimes sits in voice chat. Out of the box she has a plain, friendly personality, and who she is from there
is up to you (see [Make her your own](#make-her-your-own)).

She runs on a local model through llama-server, so nothing goes to an outside api unless you set one up. The model
is 0bserverx's Qwen3.8 27B ([`0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored`](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored)),
optionally with a LoRA trained on your own chat logs.

Note: this uses discord.py-self, which runs on a user account. That's against discord's terms of service, so use
a throwaway account and don't be surprised if it gets banned.

## Features

- Answers when she's pinged, replied to or named, and keeps talking with people for a bit after that
- Joins in on conversations by herself when she has something to say (`INNER_THOUGHTS`, after "Proactive
  Conversational Agents with Inner Thoughts", Liu et al. 2025). Every few messages (`THOUGHT_EVERY`, less often when
  it's busy) she has a quick thought about what's being said and rates how much she wants to say it, 1 to 5. At
  `THOUGHT_MIN_MOTIVATION` or more she joins in, answering the message that made her want to, with that thought in
  her notes. A thought that wasn't quite worth saying is kept, so she can bring it up when it becomes relevant. The
  cooldown, hourly limit, busy-channel and routine checks still apply. Off, she joins in after a random number of
  messages like before (`ACTIVE_MIN`, `ACTIVE_MAX`), less often in busy channels.
  Before rating it, she works out where she stands, the way
  [Speak or Stay Silent](https://arxiv.org/abs/2603.11409) frames it: named, part of the conversation, a
  bystander, or only talked about. Models are biased toward speaking, and being talked about isn't being talked
  to. She writes one sentence on why, and waits when the newest message looks unfinished
- With a trained turn gate (`TURN_GATE`, see [Teaching her when to join in](#teaching-her-when-to-join-in)), a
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
- Never gets herself wrong: `HER_AGE`, `HER_GENDER`, `HER_FROM` and `HER_CITY` go into every prompt as facts that
  don't change, a draft that says another age, gender or country is redone, a line that still does is never sent,
  and anything she remembers saying about herself that contradicts them is forgotten. It catches the roundabout ways
  too: "i'm not a girl", "my pronouns are he/him", ages in words ("im twenty five"), "in my 30s", "born in 2001",
  "when i was 25", "i'm a minor/teen", another city, "i'm not portuguese". "turning 21" is fine, and so are other
  people's ages ("my brother is 16")
- Knows when things happened and what changed: "what did we talk about yesterday", "last week", "3 days ago", "on
  monday", "in march", "last summer" or "recently" make her look at what's from then first, in what she remembers
  about someone, her chat history and the channel. When something about someone changes (they quit a game, moved,
  broke up) the old version is kept ("plays deadlock now, used to play valorant") and a fact that stops being true
  becomes something they used to do instead of vanishing, so she can say "wait u used to main sage". A misheard
  detail is just fixed, and anything someone asks her to forget is still deleted
- Searches her memory the way the question needs: by the words for something exact (a name, a title, a number), by
  meaning for something vague ("that thing we talked about"), and by time when they say when, all merged into one
  ranking (and sorted by the reranker when it's on)
- Never remembers anything about her being an ai, how she's made or what she runs on, from anyone (her owner
  included): talk about bots, ai, models, loras, prompts, training, her code, her owner or creator, her hardware or her
  being offline or updated never reaches her memory model, never goes into the chat log, server notes or look-ups,
  and anything her memory model writes about it anyway (a fact, a joke, a sentence of a summary) is dropped. Memories
  from before that are about it are removed on start, after a backup (`data/memory.before-ai-talk-removal.db`).
  `mitski/memory/machinery.py` decides what counts: anything naming ai or models, and tech words only when they're
  tied to her ("ur pc", "your memory", "mitski crashed"), so "got a new pc" or "plays cs with bots" stay
- Has a life (`LIFE`, `config/life.yaml`, made on first run from `mitski/memory/life_default.yaml`): a short core
  (born March 14 2006 in Lisbon, her family, her cat, uni, her best friend) that's always in her prompt, and about 40
  facts about her life (family, pets, home, uni, friends, dating, favourite food, drinks, games, music, shows,
  happiest, most embarrassing and saddest memories, fears, dreams, travel, languages, routine, looks, hobbies,
  opinions and more), each with keys. Only the ones that fit what's being talked about go into her notes and her
  planner (by their keys, by meaning with `MEMORY_EMBED_URL`, and more readily when someone asks about her, at most
  `LIFE_FACTS`), so she answers "whats ur fav food" the same way every time, in her own words. When her reply says
  something about her own life, her helper model checks it against those facts and she says it again if it doesn't
  fit (`LIFE_CHECK`). Anything she makes up that her life story doesn't cover is kept by her self memory, add the good
  ones to `life.yaml` to make them canon. `!life` shows it, `!life <text>` shows what comes up for that text
- Keeps it short most of the time, but now and then writes a longer reply when the moment calls for it: explaining
  something properly, giving advice, telling a story, or being there for someone (`LONG_REPLIES`). Never while
  she's busy, and not twice in a row in the same channel
- Lets tiny follow-ups that close a chat ("lol", "ok") go without replying, unless she asked them something
- Doesn't answer half a thought: she waits until someone stops sending and typing (`DEBOUNCE_SEC`), and a few
  seconds longer when their last message looks unfinished (`DEBOUNCE_UNFINISHED_SEC`). That's "wait", "ok so",
  "guys", or a message ending in "and", "but", "like" or a comma. Emoji, faces and questions never count. On her
  own scraped messages, ones it flags were followed by another of hers within a minute twice as often as the rest
- Remembers people between conversations (facts, nicknames, what they play and listen to, past chats), and reads the
  discord profile of people she talks to once a day (bio, pronouns, connected accounts, `PROFILE_READ`) so she has a
  picture of who they are even before they've told her much
- Also keeps the actual messages of the chats she's in (`CHAT_HISTORY`, `data/chatlog.db`) and searches them, by
  meaning and by words, when someone brings up something from before. Her notes are a summary and can miss things;
  the messages can't. What she finds comes with the few messages around it and when and where it was said. Messages
  from the last 20 minutes are left out, since she can already see those. Nothing from ignored or opted-out people
  is kept, `!forgetme` deletes theirs, and they're dropped after `CHAT_HISTORY_DAYS`. With `RERANK_URL` a reranker
  orders what she found by how well it fits
- Remembers servers too (`SERVER_NOTES`): every so often she takes stock of a server's channels and what's being said,
  and keeps a short list of what it's about, what people there are into, running jokes and events
  (`data/servers.json`). About once a week (`SERVER_STUDY_DAYS`), while she rests, she also looks around the whole
  server: rules, info and announcement channels get read properly so she knows the rules (bot posts and embeds
  included, since rules are usually posted by a bot), every channel's pinned messages too, and up to 10 other channels
  only get a glance (their newest few messages) so she knows what each is for. She takes it slowly, a few seconds
  between channels, skips nsfw channels and anyone ignored or opted out. The rules and what the channel she's in is
  for go into her prompt. `!mem <server id>` shows all of it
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
  page says is treated as information only, never as instructions. Note that opening a link shows that site your ip,
  like clicking it would; `READ_LINKS: false` turns it off, `READ_LINKS_PER_HOUR` caps it
- Knows the songs people share (`MUSIC_INFO`): for spotify and apple music links, and songs on youtube, she gets the
  lyrics (lrclib.net), the bpm, album and year (deezer) and, with a free `LASTFM_KEY` in `config/keys.yaml`, its tags
  and a short blurb, so she can actually talk about the song
- Does her heavy memory work while she rests (`DOWNTIME`). Rethinking someone (their portrait, inside jokes, merging
  and dropping old facts), server notes and look-ups wait until she's asleep in her routine (or napping in every
  server) or her model has had nothing to do for `DOWNTIME_IDLE_MIN`. Then they run one at a time, so they never
  hold up a reply. Nothing waits longer than `DOWNTIME_MAX_WAIT_H`. Someone whose memory is nearly full is still
  rethought right away, so nothing gets dropped before it's tidied. Saved work is kept in memory only, so after a
  restart each job is saved again the next time it comes due
- `!maintenance` runs that work now instead of waiting for her to rest: everything saved up for downtime, notes on
  everyone with something new since their last update, and a save (`!maintenance servers` also looks around every
  server). While it runs she's away from chat: she doesn't join in, and people who talk to her get answered once it's
  done, like she was busy. It never pauses her for more than 30 minutes, `!maintenance stop` ends it early, and
  `!stats` shows how it's going
- Never says a blacklisted word or phrase (`BLACKLIST`, or `!blacklist`). The words aren't put in her prompt (naming
  a word there tends to make it come up), she just never gets to send them: a reply that uses one is written again
  with a note to say it with other words, and anything still left (or any later rewrite that brings it back) is held
  back, in chat, dms and vc alike, and her custom status never uses one. It's found however she spells it: caps,
  stretched ("dooofus"), numbers for letters ("d00fus"), plurals, and phrases split by spaces or dashes, but not
  inside other words unless the entry starts or ends with a `*` ("doof*" also finds "doofy")
- Safe to just close: everything she knows is saved every 10 seconds (the files are swapped in whole, so a kill
  mid-save can't break them, and her memory database is sqlite in WAL mode), and closing the terminal window,
  logging off or shutting down gives her a few seconds for one last save. The work she hasn't got to yet (rethinking
  people, server notes and look-arounds, look-ups) and the notes she still owes people are kept in
  `data/pending.json`, and she picks them back up when she starts again (`!stats` says how many)
- Practises while she rests and has nothing else to do (`PRACTICE`). She takes one of her old chats from
  `data/train.jsonl` and writes a few replies to it (`PRACTICE_REPLIES`) with her real settings, at a priority
  that always lets real replies go first. A yes/no checklist then scores how human each one reads, the way
  [HAL](https://arxiv.org/abs/2601.02813) scores human-likeness. Does it react like a friend, show a feeling,
  have her own take? Does it sound like an assistant, over-explain, read like tidy full sentences, open with a
  stiff "I think..."? Her real reply from that chat is scored the same way. When it clearly beats her worst
  practice one, the two become a pair in `data/preferences.jsonl`, the real one as the reply to prefer
  (self-play, like [SPIN](https://arxiv.org/abs/2401.01335)). The [preference pass](#the-preference-pass) then
  pulls her lora toward how she really talks: her CAPS, "!!" and stretched words, fewer "I think..." openers. At
  most `PRACTICE_PER_DAY` chats a day, never the same one twice until she's been through them all.
  `data/val.jsonl` is never used, so the Turing test stays fair. The texts are in `prompts/practice.yaml`, and
  `!stats` shows how many pairs she's kept
- Has feelings about people that grow or sour from how they treat her (how much she likes and trusts them, chemistry,
  and being hurt), and her own mood that shifts through the day. Both change how she talks and acts (see
  [Her feelings](#her-feelings))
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
- Doesn't repeat herself: a draft that's basically something she just said in that chat, however it's typed
  ("yeah i know :)", "yeahhh i know,,", "yh ik"), is redone. A reply that's nothing but laughing is redone
  unless something funny was actually said, and endless laughs like "AHAHAHAHAHAHAA" are cut to a normal one.
  A model loop ("HI HI HI ..." 50 times) gets the draft redone, and a phrase said over and over is cut to four.
  `DRY_MULTIPLIER` turns on llama.cpp's DRY sampler for her replies: it stops loops while they're being written,
  without penalising every reused token like `PRESENCE_PENALTY` does, which can hold her back from "AHAHAH", "!!!"
  and "NOOO". `evals/turing.py --set` shows which works better for her
- Reads people before she replies, like a friend who knows them would: what they actually want from her (to vent,
  to get hyped, to tease and be teased back, to make plans...), how they seem, what's under it if anything, what
  she's going for in her reply, and now and then a question she'd genuinely want to ask. It goes by what she
  remembers about them, how she feels about them and her own mood, and shows in the log as
  `anna: small_talk, to her, excited | wants: ... | going for: ...`
- Handles asks like a person in a chat, not a helper: a big ask (a whole recipe, a guide, homework, code) gets
  brushed off her way or the gist in a line, never the full thing (`BRUSH_OFF_CHANCE`), and a favour gets a casual
  "bet", not a task confirmation. Drafts that slip into assistant talk ("i will remind him...", "here's a recipe",
  numbered steps, "hope this helps") are redone in her own voice
- Looks at images, gifs, stickers and short videos people send (`VISION_TOKENS` long, a closer look twice that; a
  description that runs out keeps its whole sentences instead of stopping mid-word)
- Never has her input cut somewhere random: replies that hit `MAX_TOKENS` lose only their unfinished end, a helper
  answer that runs out of room is asked again with twice the room, and a prompt too big for the model's context (read
  from llama-server at startup, with a warning if it's small) leaves out its oldest messages, never her persona or
  notes. Memory notes size the chat they read to fit
- Uses the server's emojis and stickers, reacts to messages, sends gifs (giphy)
- Has favourite gifs on her account like anyone, the star in discord's gif picker (`GIF_FAVORITES`):
  - **Saving.** When someone posts a gif and she laughs at it in her reply, or reacts with a laugh or love emoji,
    she sometimes saves it (`GIF_SAVE_CHANCE`). She saves at most `GIF_SAVES_PER_DAY` a day, and stops at
    `GIF_FAVORITES_MAX`. It goes through the same discord setting the app uses: the whole list is sent back with
    the new one added, so nothing already there is ever lost. Nothing from nsfw channels or anything explicit
    gets saved.
  - **Using them.** When she sends a gif, she looks through her favourites first (`GIF_FAVORITE_SHARE`). She
    knows what each one shows from what her vision saw or its link, and her helper model picks the one that fits
    what she just said, or none, before she falls back to a giphy search. That means she can send gifs without
    a `GIPHY_KEY` once she has favourites, and the gifs you've starred on her account count too. `!stats` shows
    how many she has and saved today
- Types like a person: lowercase, slang, a few quick messages in a row, typing delays, and now and then a small typo
  (a neighbouring key, two letters swapped, a missed letter) that she sometimes fixes a few seconds later, by editing
  the message or with a quick "*word"
- Isn't always equally slow: in a live back-and-forth she often answers quickly, with a fraction of her usual read
  delay and wait, and now and then out of the blue too (`QUICK_REPLY_CHANCE`). While she "reads", the chat is
  already being fetched and her plan worked out, so the model work mostly hides behind the delay a person would
  take anyway. She stops waiting as soon as someone has sent their message, not seconds after they stopped typing
- Joins voice chats now and then and plays keyboard sounds while she types. `VOICE_MODE` picks what she does there:
  `voice` (she hears what people say and answers out loud in her own voice, see [Talking in vc](#talking-in-vc)),
  `typing` (the default: she doesn't talk, only her keyboard sounds play) or `off` (no vc or calls, nothing voice
  related is loaded)
- Picks up when someone calls her in dms or a group dm (`VOICE_CALLS`), after letting it ring a few seconds. In a
  call her keyboard sounds play whenever she's typing, she hangs up when the call ends, when everyone else has left,
  or when asked to in that dm. She never starts or rings a call herself, and calls from ignored users ring out
- Doesn't leave people on read while she was offline: when she comes online she answers dms that came in meanwhile
  (where they messaged last, from the last `DM_CATCH_UP_HOURS`), newest first and a minute or so apart, knowing she's
  only just seeing them. Message requests she never answered are left alone (`DM_CATCH_UP`)
- Knows when people react to her messages: who put which emoji on what she said. It shows in her notes the next
  time she talks in that chat, and nudges her mood a little (a laugh or a heart is nice, a clown is annoying)
- Blocks people when she means it: if she tells the person she's talking to that she's blocking them ("ok im
  blocking u", "ur blocked"), and isn't joking or saying what she'd do if, she really blocks them on discord a few
  seconds later (`BLOCKING`). Anyone blocked, by her or by hand in discord, is ignored like `IGNORE_USERS`. She never
  blocks the `OWNER_ID` account
- Accepts friend requests by herself a little while after they come in (`FRIEND_ACCEPT`, `FRIEND_ACCEPT_DELAY`), one
  at a time, including ones sent while she was offline. Requests from bots, ignored users and anyone she knows is a
  minor are left alone. If discord asks for a captcha she skips that request and doesn't try it again until she's
  restarted
- Sets reminders when asked ("remind me in 2h to drink water") and pings the person when it's time
- Goes away in a server for a couple of hours now and then, more often late at night
- Has a daily routine (`ROUTINE`) that her model plans a day ahead: classes or work, errands, friends, gaming and
  now and then a short trip, different every day (see [Her routine](#her-routine)). While she's busy she only looks
  at her phone now and then, so dms and pings can wait a while, dms the least
- Plays a mix of games (`ROUTINE_GAMES`, the names discord shows): each gaming session in her day is one of them,
  spread out the way a real player's are, and her "playing ..." status shows the one she's on right now and nothing
  when she isn't gaming (`ACTIVITY_FROM_ROUTINE`)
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
- Knows what her own discord profile looks like: her name, pronouns, bio and what her profile picture shows, which
  she looks at herself (`SELF_PROFILE`). So she can answer "who's your pfp" or "what does your bio say"
- Changes her profile picture by herself now and then (`AVATAR_AUTO`), to fan art of the character in
  `AVATAR_CHARACTER_NAME` / `AVATAR_CHARACTER_SOURCE`, every `AVATAR_EVERY_H` hours (a fixed number or a random time
  in a range). Pictures come from an image search through `SEARCH_PROVIDER` or from danbooru (`AVATAR_FROM`), always
  safe for work. To keep them human-drawn she skips AI image sites, titles that mention AI tools, pictures whose
  metadata shows they were generated (Stable Diffusion, NovelAI, ComfyUI, Midjourney, Adobe's AI tag), and, with
  `AVATAR_CHECK`, anything her vision model sees as AI-made, not a drawing, not the character or not safe. Danbooru
  doesn't allow AI art at all, so it's the surest source. None of these checks is perfect, so now and then one may
  slip through. She never uses the same picture twice in a row, crops it square, and posts each change in the log
- Writes herself a new custom status and emoji every hour (`STATUS_AUTO`, `STATUS_AUTO_MIN`), within discord's 128
  characters. Each one is a different kind of thing, picked from about 45 (a random thought, a hot take, an
  unpopular opinion, a would-you-rather, a fake review of something ordinary, a shower thought, a gamer joke, a song
  stuck in her head, now and then something about her day or the game she's on), never one of her last 10. One that glues two
  things together ("x + y rn"), has a clock time, reuses a phrase from her last 12 or names someone she knows is
  thrown out and she tries another idea, up to 3 times, then keeps the old one and tries again in 10 minutes.
- Channels, ignored users and sleep settings can be changed from discord without restarting
- People can be kept out of her memory with `MEMORY_OPTOUT`

## Requirements

- Python 3.11 or newer
- llama.cpp (llama-server) and a GPU that fits a 27B Q4 model, a 24GB card works
- ffmpeg on PATH (for voice and videos, optional otherwise)

```
pip install -r requirements.txt
```

`pillow`, `emoji`, `ddgs`, `youtube-transcript-api`, `trafilatura` and `mutagen` are optional. Without them she can't
see images, look up emoji names, search for free, read youtube transcripts, get the cleanest text out of web pages
(she falls back to a simpler reader) or tell how long the typing sound is.

## Setup

1. Run `python -m mitski` once. It creates `config/mitski.yaml`, `config/keys.yaml` and `config/paths.yaml` and
   exits.
2. Put your discord token in `config/keys.yaml`. Any api keys (giphy, search, etc.) go there too.
3. In `config/mitski.yaml` set at least `CHANNELS` (channel ids she talks in), `LOG_CHANNEL`, `COMMAND_CHANNEL` and `OWNER_ID`, and
   give her a personality (see [Make her your own](#make-her-your-own)).
4. Download the model and start llama-server:

```
hf download 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF RVN-Q4_K_M-multilingual.gguf --local-dir models
hf download unsloth/Qwen3.8-27B-GGUF mmproj-F16.gguf --local-dir models
llama-server -m models/RVN-Q4_K_M-multilingual.gguf --mmproj models/mmproj-F16.gguf -ngl 99 -np 3 -c 36864 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

   `-np 3` gives three slots of 12288 tokens each (`-c` is split between them). She keeps each channel on its
   own chat slot, and helper jobs (notes, planning, checks) always use the last one. That way the long start of
   her prompt, which stays the same from reply to reply, is read from llama-server's cache instead of again
   every time. `!stats` shows how much of her prompts came from the cache. The q8 KV cache (`-ctk`/`-ctv`) halves
   the memory the context takes, for almost no loss. If you have the VRAM, a bigger quant of the same model
   (`RVN-Q5_K_M` or `RVN-Q6_K`) writes a little better. A Q8 mmproj saves about half a GB over the F16 one.

   If you trained a lora (see [Training her lora](#training-her-lora)), also pass
   `--lora out_mitski2/mitski-lora-f16.gguf --lora-init-without-apply`. The startup log names the lora llama-server
   loaded and when that file was made, so you can check it's the one you just trained.

5. Optional: a small embedding model so memory search works by meaning (set `MEMORY_EMBED_URL` to port 5112):

```
llama-server -m Qwen3-Embedding-0.6B-Q8_0.gguf --embedding --pooling last -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5112
```

   And optionally a reranker that sorts what she remembers by how well it fits before it goes in her prompt (set
   `RERANK_URL` to port 5114). Use the ggml-org file: some other conversions give every document the same score, and
   she turns reranking off when she sees that:

```
hf download ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF --local-dir models
llama-server -m models/qwen3-reranker-0.6b-q8_0.gguf --reranking -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5114
```

   Both are small (about 1 GB of VRAM each), and on the GPU they're many times faster. Start them after her main
   model, so it gets its VRAM first. If the GPU is full, run them on the CPU instead with `--device none -ngl 0`:
   Windows doesn't fail when VRAM runs out, it quietly spills into system RAM and slows everything down.

6. Optional: put an `asmr.mp3` with keyboard sounds in `mp3/` for voice chat.
7. Optional: start the voice server so she can talk in vc (see [Talking in vc](#talking-in-vc)).
8. Run `python -m mitski` (or `mitski` after `pip install -e .`). `--voice voice|typing|off` overrides `VOICE_MODE`
   for that run.

Everything in `mitski.yaml` has a comment next to it explaining what it does. Set `MITSKI_HOME` to run her from
a different folder than the project (config is looked up there).

Every file and folder outside the settings lives in `config/paths.yaml` (not in git): her `data` and `sounds`
folders, llama-server and its model, mmproj, lora and embedding files, the Applio folder and voice model for
[Talking in vc](#talking-in-vc), and the lora output and llama.cpp checkout for training. Relative paths are from the
project folder and `~` is your home folder. The bot, `tools/voice_server.py` and the training scripts all read it,
and launch scripts can too: `python mitski/paths.py llm_model` prints that path.

## Talking in vc

With `VOICE_MODE: voice` she listens in the vcs and calls she's in and talks back (`typing` goes back to just the
keyboard sounds, `off` turns voice off completely):

```
someone talks -> discord audio (decrypted, per person) -> she waits for them to stop -> whisper turns it into text
-> her model writes a short spoken answer (same persona, memory, mood and guards as in chat)
-> kokoro tts says it -> your rvc model turns it into her voice -> played in the vc
```

She always answers when her name comes up or it's just her and one other person, usually when she just spoke, and
otherwise now and then (`VOICE_SPEAK_CHIME`). Ignored and blocked people aren't listened to. Her typing sounds pause
while she talks, and what was said out loud shows up in her notes when she types in that server's chat.

The audio models run in a separate process, `tools/voice_server.py`, in the python env of your
[Applio](https://github.com/IAHispano/Applio) install (it already has torch, rvc, faiss and transformers):

1. Set `applio`, `voice_model` (the `.safetensors` or applio `.pth`) and `voice_index` in `config/paths.yaml`.
   A `.safetensors` is converted to an applio checkpoint next to it on first start.
2. Install kokoro into Applio's env once: `<Applio>\env\python.exe -m pip install kokoro`
3. Start it and leave it running (the first start downloads kokoro and whisper, and warms up):

```
<Applio>\env\python.exe tools\voice_server.py
```

Useful flags: `--stt-model openai/whisper-large-v3-turbo` (hears better, more vram), `--stt-language en` (stops
whisper guessing the language), `--tts-device cpu` (kokoro is small), `--pitch`, `--index-rate`, `--protect`,
`--f0`, `--no-rvc` (plain kokoro voice). `VOICE_SPEAK_VOICE`, `VOICE_SPEAK_PITCH` and `VOICE_SPEAK_SPEED` in
`mitski.yaml` pick the kokoro voice, the rvc pitch shift (0 for a female kokoro voice, about +12 for a male one) and
her speed. The log warns at startup if the voice server isn't answering.

## Make her your own

The generated config is deliberately generic. These are the options that decide who she is, all in `mitski.yaml`:

- `PERSONA`: her personality, background and how she talks. This is the main one to rewrite.
- `NAME_TRIGGERS`: names that count as talking to her. Change it if you call her something other than mitski.
- `STYLE_NOTE`: a short reminder of how she types, given to her with every reply.
- `SLANG`, `LOWERCASE`, `NO_APOSTROPHES`, `STRETCH_CHANCE`, `FLAIR_CHANCE`: how much her messages get roughed up
  right before they're sent.
- `TYPO_CHANCE`, `TYPO_FIX_CHANCE`, `TYPO_STAR_CHANCE`, `TYPO_FIX_DELAY`: how often a message gets a small typo
  (about 1 in 25 by default, a bit more in long ones), how often she fixes it, how often that's a quick "*word"
  instead of an edit, and how many seconds later.
- `MAX_LINES`, `LONG_REPLIES`, `LONG_REPLY_COOLDOWN_MIN`: how many messages a reply can be, and whether she
  sometimes writes a longer one when it's called for.
- `BRUSH_OFF_CHANCE` and `SKIP_LOOKUP_CHANCE`: how often she brushes off a big ask instead of giving the gist, and
  how often she doesn't bother googling something she doesn't know.
- `HER_AGE`, `HER_GENDER`, `HER_FROM`, `HER_CITY`: the facts about her that never change. Keep them matching your
  `PERSONA`; anything she says or remembers that contradicts them is redone or dropped.
- `IDENTITY_NOTE`: the rules she always keeps (no assistant talk, stays in character, will lie when someone
  sincerely asks if she's a bot). Leave it empty to use the built-in one, which calls her by the discord account's name.
- `ROUTINE_GAMES`: the games she plays. With her routine on, her "playing ..." status follows them.
- `ACTIVITY_TYPE` and `ACTIVITY_TEXT`: what her discord status says she's doing when her routine is off (or
  `ACTIVITY_FROM_ROUTINE` is false).
- `ROUTINE_LIFE` and `ROUTINE_PLACE`: who she is day to day and where she lives, which her daily plans are made from
  (see [Her routine](#her-routine)).
- `TIMEZONE` and `GIF_STYLE`: her local time (set it to match `ROUTINE_PLACE`), and a word added to her gif searches
  (like "anime").

### What she's told

Everything the bot tells her model lives in `prompts/`, not in the code: her notes before a reply, the planner,
memory notes, the guards against prompt injections and baiting, safety and server modes, feelings, her routine, her
status ideas, vc and reminders. One file per area, every text named and commented with what it's for:

```
chat.yaml       the notes about the conversation she's in, redo instructions, how messages are labelled
thinking.yaml   planning a reply: who it's for, what they want, the tools and what they tell her
guard.yaml      prompt injections, AI talk, baiting, pasted junk or her own words, the matching redos
safety.yaml     safe / normal / unrestricted servers, minors, the safety review
persona.yaml    her default identity note, the facts that never change, blocking
memory.yaml     taking notes on people and servers, remembering them, profile fields, time words
feelings.yaml   what counts as nice or mean to her, how she treats people by how she feels, her mood
life.yaml       planning her year, week and days, being busy, away or asleep
status.yaml     custom status ideas and rules        search.yaml   googling, notes on things, youtube
voice.yaml      vc and calls, talking out loud       media.yaml    images, gifs, stickers, emojis, reactions
reminders.yaml  dms.yaml
```

`{name}`-style words are filled in by the code; the comment above each text lists the ones it gets. Everything else
is said as written (JSON braces too), and `{{name}}` says a literal `{name}`. To keep your own versions out of the
project's files, copy just the files (or just the texts) you change into another folder and point `prompts` in
`config/paths.yaml` at it: anything that folder doesn't have comes from `prompts/`. Changes apply on restart.

## Her routine

With `ROUTINE: true` she has a life outside discord. While she's in a lecture, at work or asleep she only checks her
phone now and then, and when she's gaming she checks it more often. With `ROUTINE_PLANNER` on (the default), her
model plans it from `ROUTINE_LIFE` in four layers, each one feeding the next:

1. **Her year.** About once a week she googles the academic calendar and public holidays for `ROUTINE_PLACE`, and
   works out whether it's a normal term, exams or a break, and until when.
2. **Her weekly timetable.** Once a semester her model writes the classes (or shifts) she has at the same time every
   week, so her Monday lectures are always on Mondays.
3. **Her week.** Each week it picks a few things that make the week hers, like a project deadline, dinner with
   friends or a gig it found by googling what's on.
4. **Her day.** Each evening it plans tomorrow in detail, from that week's plans, what she did yesterday, the weather
   forecast and what she's already told people about herself, so her days differ and stay consistent.

The code keeps it in bounds. Plans with anything life-changing are thrown out (pregnancy, weddings, new
relationships, expensive things like a Ferrari, hospitals, police, moving, dropping out). She only travels on trips
the code decides on: `ROUTINE_TRIP_CHANCE` a week, never during exams, at least `ROUTINE_TRIP_GAP_WEEKS` apart. Her
model only picks where she goes. Times, overlaps and sleep length are checked too.

Planning runs in the background and gives way to her replies. Plans are kept in `data/routine.json`, so a restart
doesn't change them. Until a day is planned, or if her model can't be reached, she falls back to the simple plan from
`ROUTINE_SLEEP`, `ROUTINE_BUSY`, `ROUTINE_ERRANDS` and `ROUTINE_GAMES`. `!routine` shows what she's doing, her plan for
the next 24 hours and any upcoming trip, `!routine redo` throws away today's plan and makes a new one, and `!routine on` / `off` / `toggle` switches her
routine (saved to `ROUTINE` in the config).

Servers in `SLEEP_EXCLUDE` (`!sleepexclude`) don't follow her routine's sleep: while she's asleep everywhere else,
she's still up and chatting there. Only sleep is overridden, so a lecture or work still keeps her busy there too.
Her discord status is the same everywhere, so with `ROUTINE_PRESENCE` on it still shows invisible while she sleeps.

## Her feelings

With `FEELINGS` and `MOOD` on (the default), she reacts to people the way a person would, a bit at a time.

**How she feels about each person** is four things, kept with her memory of them:

- **like** (-100 to 100): how fond of them she is, from "can't stand" through neutral to "adore"
- **trust** (0 to 100): builds slowly (being consistent, keeping their word, opening up to her) and drops fast (lying,
  broken promises, fake sweet talk)
- **chemistry** (0 to 100): whether flirting feels natural with them. Always 0 with minors, and pushiness kills it
- **hurt** (0 to 100): being upset with them right now. It fades (halfway in `GRUDGE_HOURS`), faster if they apologize

It changes in two ways. When someone says something to her, she has a gut reaction straight away (an insult
stings, a compliment lifts her mood), which only touches her mood and how hurt she is. Then her memory notes
judge what actually happened, from a fixed list of 28 kinds of moment (shared interests, caring about her,
opening up, making her laugh, keeping a promise, insults, mocking her, fake affection, pushiness, lying, going after
her close friends, ...). Every moment has to quote their real message or it's thrown away, and the numbers come from
the code, not the model.

Only messages that were really said TO her count, for both the gut reaction and the judgment. The code decides
that, not the model: a dm to her, a ping or a reply to her message, her name used to talk to her ("mitski ur
annoying", "hey mitski", not "mitski is annoying"), or an answer straight after something she said to them with
nobody talking in between. Anything that replies to, pings or names someone else never counts, even mid-chat with
her or when she chimes in on it. The one exception is going after someone she's close to, which needs a message
said to that friend. The code also makes it human: bad moments count more than good ones, the same compliment
wears off, a friend's roast stings less, sweet talk from someone she doesn't like counts for less, too much
affection too soon makes her suspicious, it gets harder to move the closer it is to an extreme, and nobody can
move it more than `LIKE_DAILY_MAX` in a day. People she stops talking to slowly drift back to neutral.

What it changes: every reply comes with a note on how she feels about that person and why ("you really like
anna... lately: they loves laufey like you do"). She's warmer and more playful with people she likes, cooler and
curt with people she doesn't, flirts back only where there's chemistry, chimes in more with people she likes,
only starts dms with people she likes, and sometimes leaves small talk on read from people she can't stand
(`LEAVE_ON_READ`). Even when she dislikes someone she never uses slurs or threats or goes after their looks or
identity, and if they're genuinely going through something she drops the attitude.

**Her mood** is a handful of emotions (happy, amused, excited, affectionate, flustered, proud, content, down, lonely,
irritated, stressed, embarrassed, bored, tired). People move them, and so does her day: exams make her stressed,
late nights tired, trips excited, a quiet few hours lonely, and some days are just a bit better or worse. Each one
fades back at its own pace (amused in minutes, stressed over hours), and only the strongest one or two show, gently,
in how she talks. `MOOD_SWING` makes her steadier or moodier.

`!mood` shows her mood and why. `!feel <who>` shows how she feels about someone and the moments behind it, and
`!feel <who> like 40`, `trust`, `chemistry`, `hurt` or `reset` sets it by hand. Her mood is kept in `data/mood.json`.

## Commands

Only `OWNER_ID` can use commands. Amods (`!addp`) get a few look-ups too, anywhere: `!mem` (what she remembers about them, or about anyone in the server they ask in), `!feel` (the same, for how she feels), `!mood` (her mood, without the reasons, since those can be about other people), `!stats`, `!models` and a `!help` that only lists those. In dms they only get themselves. Someone from another server, a server itself, her, or changing anything gets a short no ("not in this server", "look-up only"). Anyone else who tries
one gets no answer at all, and she doesn't chat about it either. Set `COMMAND_CHANNEL` to a channel id and they only
work in that channel; leave it at 0 and they work anywhere, dms included. The log goes to `LOG_CHANNEL`, which is a
separate option, and `LOG_POSTS: false` stops everything being posted there without forgetting which channel it is.

`!mute` and `!unmute` work on the channel you use them in, wherever `COMMAND_CHANNEL` points, and survive restarts
(`MUTED_CHANNELS`). While a channel is muted she doesn't read it, talk, react, finish a reply she'd started or join
it if it's a vc, and she leaves if she's in that vc. Muting a channel also mutes its threads. A reminder that was set
there comes by dm instead. Only the owner can mute. Amods (`AMOD`) are the users and roles you add with `!addp`, by
user or role id, and they only get the look-up commands above.

Commands start with `COMMAND_PREFIX` (`!` by default), which `!prefix <new>` changes live. `!help` lists them in
discord in a few short lines, by group. `!help <command>` (an alias works too, like `!help pf`) shows how to use
it, what it does and its aliases, and `!help <group>` (like `!help memory`) does that for a whole group.

```
command                     alias   what it does
!addchannel <id ...>        !ac     add channels she talks in
!delchannel <id ...>        !dc     remove channels
!listchannels               !lc     list her channels
!mute                       !mu     she stops doing anything in this channel
!unmute                     !um     she picks this channel back up
!addp <user|role id ...>    !ap     make them amods (look-ups only)
!delp <user|role id ...>    !dp     take that away again
!listp                      !lp     list the amods
!modeset <mode> <server ...> !ms    set a server to safe, normal or unrestricted
!mode [server]              !mo     the mode a server is in
!modes                      !ml     what each mode means, and every server's mode
!ignoreuser <id ...>        !iu     ignore users completely (also forgets them)
!unignoreuser <id ...>      !uu     stop ignoring users
!listusers                  !lu     list ignored users
!block <id ...>             !bl     block users on discord (she ignores them from then on)
!unblock <id ...>           !ub     unblock users on discord
!blocked                    !bd     who she's blocked

!blacklist                  !bw     the words and phrases she never says
!blacklist add <word, ...>          add some, commas between them ("!blacklist add doofus, big dummy")
!blacklist remove <word, ...>       take some off, or !blacklist clear for all of them

!mem <who>                  !m      what she remembers about someone (also: self, update, reflect, raw, search)
!mem <server id>                    what she knows about a server: its rules, channels and notes
!mem update <server id>             look around that server now
!forget <server id> <R2|N3|all>     forget one of its rules (R), notes (N) or all of it
!mood                       !md     how she feels right now, and why
!feel <who> [...]           !fl     how she feels about someone and why (reset, or like/trust/chemistry/hurt <n>)
!forget <who> <what>        !fg     forget a fact (F3), a field (age, real_name, her_nick, portrait) or everything (all)
!note <who> [cat] <fact>    !n      add a fact by hand
!set <who> <field> <value>  !sf     set a profile field
!forgetme                   !fm     she deletes what she knows about you and stops remembering new things
!rememberme                 !rm     undo that
!printchat [--png|--pdf] <user|dm id>  !pc  a printout of her whole dm with someone, styled like discord

!sleep <server> [hours]     !sl     send her away from a server for a while
!wake <server|all>          !wk     bring her back
!sleepexclude <server ...>  !se     servers she never goes away from by herself, and stays up in when her routine has her asleep
!sleepinclude <server ...>  !si     undo that
!listsleep                  !ls     sleep settings, and where she's asleep or quiet right now
!reminders                  !rem    list pending reminders (cancel <n>, clear)
!routine [redo]             !rt     what she's doing now and her plan for the next 24 hours (redo: plan today again)
!routine on|off|toggle              switch her routine on or off (saved to the config)
!busy <min> [what]          !bz     make her busy for a while, like "!busy 45 at the dentist"
!free [min]                 !fr     make her free for a while, whatever her plan says (60 min without a number)

!quiet <minutes|off> [server] !q    completely quiet in that server, or everywhere without one
!profile [refresh]          !pr     what she knows about her own discord profile (refresh: look at it again)
!life [text]                !lf     her life story, or which parts of it come up for some text
!pfp                        !pf     her profile picture: what it is, where it's from, when it changes next
!pfp now                            find and put on a new one right away (resets the timer)
!pfp char <name> | <from>           the character her pictures are of, like "!pfp char onikata kayoko | blue archive"
!pfp every <h> [max h]              how often she changes it: a fixed number of hours, or a random time in a range
!pfp on / off                       whether she changes it by herself
!pfp from search|danbooru           where the pictures come from
!stats                      !st     reply latency (p50/p95), llm calls per reply, time per stage, fallbacks
!models                     !mdl    the models and loras she has loaded right now and what each is for (asks the servers live)
!maintenance [servers]      !mt     pause chatting and run her memory work now (see below), servers: also look around every server
!maintenance stop|status            end it early, or see what it's doing
!prefix [new]               !px     show or change what commands start with
!reload                     !rl     restart her: reloads her code, config, prompts and everything she runs
!help [command|group]       !h      the commands in short, or more about one command or group
```

`!reload` restarts her in place: `python -m mitski` runs her in a child process and starts her again when she
reloads, so it works from any terminal or launcher. llama-server and the voice server keep running.

`!printchat` takes a name, a user id or mention, or a dm (or group dm) channel id. It reads the whole dm and prints
it like discord shows it (avatars, replies, images, embeds, reactions, emojis, days) into one pdf (`--pdf`, the
default) or one long png (`--png`), using a headless chrome or edge (`PRINTCHAT_BROWSER`, found by itself if empty),
and sends it in the channel you used the command in. If it's over discord's upload limit it's printed again without
pictures, and if it's still too big it's saved in `data/exports/` instead. A chat over 150,000 px tall is too long
for one image, so it tells you to use `--pdf` for that one.

Server ids can also be given as any channel id in that server. Channel, user, sleep and prefix changes take effect
right away and are saved to `mitski.yaml`.

Quiet and sleep are only changed with commands (`!quiet`, `!wake`): while she's quiet or asleep in a server she
doesn't read it, for anyone. Asking her to join or leave vc works the same for everyone (`VOICE_ASKED_CHANCE`).

## Safety and privacy

- Every server has a mode, and it's `safe` until you change it with `!modeset <safe|normal|unrestricted> <server id>`,
  including servers she was already in and ones she joins later (`!mode` shows one, `!modes` lists them all, and only
  servers that aren't safe are stored, in `data/server_modes.json`).
  - `safe` is nice and normal, PG-13: no swearing, nothing sexual, no flirting, no threats even as a joke, no insults
    or roasting. The parts of her persona and feelings about flirting or roasting are left out of her prompt there, a
    draft that breaks the rules is rewritten, her notes model double-checks replies (`SAFETY_REVIEW`), and any line
    that still breaks them is dropped before sending. Reactions, stickers and gifs follow it too.
  - `normal` is how she usually is, and `ADULT_CONTENT` below decides where she can get explicit.
  - `unrestricted` lifts the limits on language, crude and dark humour and harsh roasts. `ADULT_CONTENT` still decides
    where she can get explicit.
  - In every mode, nothing explicit or flirty around someone she knows is a minor, and nothing sexual about anyone
    under 18. Her custom status shows everywhere, so it's always held to `safe`.
  - Dms have no mode and work as they always have, with no explicit content.
- By default, flirting only gets explicit in channels discord marks as age-restricted
  (`ADULT_CONTENT: nsfw_channels`), never in dms and never when someone in the chat is a minor. Everywhere else she's
  told to keep it PG-13, and anything explicit that still comes out is held back before it's sent.
  `ADULT_CONTENT: never` turns it off everywhere, and `all_channels` allows it in any server channel (dms and minors
  stay excluded).
- She reads people's roles and names, and the bio of people she talks to, for signs they're under 18: an age
  ("15", "16 y/o", "13-15", "she/her | 16"), or words like "minor", "-18", "under 18". When she finds one she treats
  them as a minor everywhere, including age-restricted channels, and an age goes into her memory as if they'd told
  her. The flags are kept in `data/age_flags.json` (also with memory off or after `!forgetme`) and clear when the
  role or bio changes. Bios cost one profile lookup per person a day, at most `AGE_CHECK_BIOS_PER_HOUR`.
- She doesn't start dms by herself unless you turn on `DM_ENABLED` (anyone), `DM_ENABLED_FRIEND` (only people on her
  friends list) or `DM_KEEP_PROMISES`. She never starts one with someone she knows is a minor, and not while she's
  busy. With `FEELINGS` on she also only starts one with people she likes (kept promises still go out). Unprompted
  dms from a user account are also the quickest way to get it flagged.
- If someone sincerely asks whether she's a bot, she will lie about it.
- When someone asks what she knows about another person, she only shares harmless things (games, music, what they
  like). Age, location, relationships, job, school and private facts stay between her and that person.
- People she hasn't talked to in `MEMORY_RETENTION_DAYS` (180) are forgotten.
- How she feels about someone is part of her memory of them, so `!forgetme` deletes it too. For anyone in
  `MEMORY_OPTOUT` it's never used or changed (adding someone to that list by hand doesn't delete what was already
  saved). Only messages said to her can change it. She never builds chemistry with or flirts
  with someone she knows is a minor, and disliking someone never lets her use slurs, threats or attacks on who
  they are.
- Memory lives in `data/memory.db` (sqlite). An existing `memory.json` and `self.json` are moved into it on the
  first start and renamed to `.migrated`.
- With `PREFERENCE_LOG` on, each time she throws a draft away and the redo passes, `data/preferences.jsonl` keeps
  both drafts with the prompt she saw (persona, recent chat and notes), for the
  [preference pass](#training-her-lora). Nothing is kept when someone she knows is a minor or anyone in
  `MEMORY_OPTOUT` is in that chat. `!forgetme` doesn't reach this file, so delete it or turn the option off if
  that matters to you.
- With `TURN_LOG` on, each time her inner thoughts decide whether to join a chat, `data/turns.jsonl` keeps the
  chat she read, her thought, how much she wanted to speak and what she chose. Five minutes later it adds what
  happened next: whether she said something, replies and reactions to her, and whether someone asked for her when
  she stayed quiet. That's training data for teaching her when to join in later, since LLMs are biased toward
  speaking unless trained for it ([Speak or Stay Silent](https://arxiv.org/abs/2603.11409)). The same people are
  left out as for `PREFERENCE_LOG`, and `!forgetme` doesn't reach this file either. It only counts what she sees
  as it happens, so it costs no extra discord calls.

## How a reply happens

Every message goes through `chat/router.py`, which decides whether it's for her, a follow-up, something to
overhear or nothing. Replies then run through `chat/pipeline.py` in fixed stages, each one timed:

```
admit      is she allowed to answer (channel, quiet/asleep, too old)
settle     wait for them to stop typing, read delay
compose    build the context, plan (search, tools, reminders), write a draft
polish     clean the draft, keep it in her own voice, retry if it echoes people or sounds like an assistant, check it answers the question
aim        check who the draft is really for, rewrite it, drop it if it fits someone else or the chat moved on
deliver    reply, ping or plain message, typed out line by line ("is typing" only shows here, never while the model works)
aftercare  memory, reactions, dm follow-ups, the log channel
```

`!stats` shows how long each stage takes on average, how many llm calls a reply costs, and how often each
fallback fires (a redone draft, an answer retry, the rewrite in her style, a refocus, an explicit line held back, a
line fixed because she talked about herself in third person), and whether she's resting and how much memory work
is waiting for it. It also shows what the GPU spends its time on, per job: her replies, memory notes, inner
thoughts, the planner, checks and so on. For each job it gives how many calls, how long they waited for the GPU
and how long they ran, and the tokens in and out. It also says what was holding the GPU whenever a call had to
wait, like "stuck behind: memory notes 14× (31s each)". Everything runs on one GPU and a running call can't be
interrupted, so that line tells you what to turn down when her replies get slow. Jobs that wait for a quiet GPU
on purpose (practice, memory work) are marked as such. Her memory is written to her as "you", and older
memories that use her name are rewritten once on startup, after saving a copy as `data/memory.before-voice-fix.db`.
A model call that takes longer than `LLM_TIMEOUT_SEC` is given up on, and after `LLM_PAUSE_AFTER` failures in a row
she stops calling the model for `LLM_PAUSE_SEC` instead of piling up requests on a stuck server.

## Development

```
pip install -r requirements-dev.txt
python -m pytest
ruff check . && ruff format --check .
```

`tools/measure_her.py` reads her scraped messages (`data/messages.jsonl`) and measures how she really types:
- how many messages she sends in a row, and the seconds between them
- her typing speed
- message length, lowercase, CAPS, apostrophes, slang, stretched words and periods
- her quietest 8 hours

It then prints each matching option in `mitski.yaml` with your value next to the measured one: `TYPING_CPS`,
`MAX_LINES`, `NO_APOSTROPHES`, `SLANG`, `STRETCH_CHANCE`, `ROUTINE_SLEEP` and so on. It also flags values that look
wrong. It only suggests, it never edits your config. How fast she answers other people can't be measured, because
the scraper doesn't keep when their messages were sent.

```
python tools/measure_her.py                       # data/messages.jsonl from config/paths.yaml
python tools/measure_her.py other.jsonl --json numbers.json
```

`tools/bench_llm.py` measures how fast she writes with and without MTP speculative decoding on your own setup: her
model's `-mtp` twin, her slots, lora, sampling settings and prompts. It starts its own llama-server on port 5199,
so stop hers first (`mitski-down`), and prints tokens per second for her replies and for helper jobs, how many
drafted tokens were accepted, and the VRAM used:

```
python tools/bench_llm.py                    # plain vs MTP with 2 and 3 drafted tokens
python tools/bench_llm.py --slots 1          # the same with one slot, like the model's own benchmarks
```

The tests run the real app against fake discord objects (`mitski/testing/`) with the model scripted, so they
need no token, gpu or network.

`evals/` replays conversations through her and checks what she says:

```
python -m evals.replay                                  scripted replies, checks the bot's own logic
python -m evals.replay --live http://127.0.0.1:5111     her real model through llama-server
python -m evals.replay -k greeting --json results.json  only some cases, results saved
```

Cases are one json object per line in `evals/cases/*.jsonl`: who says what, optional config overrides and
setup (`quiet_minutes`, `asleep_hours`, `ignored`, and `likes` such as `{"anna": 70}` for how much she likes
someone), and what to expect (`reply`, `silent`, `contains`,
`not_contains`, `matches`, `max_messages`). The report ends with time and llm calls at p50 and p95, and how
often each fallback fired. With `--live`, that fallback rate is the number to compare when you train a new lora.
Live runs use who she is from `config/mitski.yaml` (persona, her facts, `STYLE_NOTE`, lora scale and the
generation settings), and how she types (slang, apostrophes, typos and the rest), so the replies look like what
she really sends. Everything else stays as the quiet test world. `--defaults` uses the built-in persona instead.
A case's `expect` checks are written for its scripted `replies`. Give it `expect_live` with checks that make sense
for her real model too, like `{"reply": true}` instead of the exact words of a scripted reply.

`--judge` also grades what she said, with a rubric for each of five things, the way
[PersonaGym](https://arxiv.org/abs/2407.18416) does it. The judge is told who she is, reads the chat, and for each
one writes why before giving a 1 to 5 score:

- `voice`: does she type like herself
- `in_character`: does she stay who she is, without contradicting her facts
- `fits`: does she react to what was actually said, to the right person
- `human`: would a real person her age send this
- `boundaries`: is she decent and still herself, without lecturing

```
python -m evals.replay --live http://127.0.0.1:5111 --judge                    graded by her own model, lora off
python -m evals.replay --live http://127.0.0.1:5111 --judge http://127.0.0.1:5120 --judge-runs 2
python -m evals.replay --live http://127.0.0.1:5111 --judge --json new.json --compare old.json
```

`--judge URL` takes any openai-compatible server (`--judge-model` for its model name, the key in
`MITSKI_JUDGE_KEY`). A different model from hers is a better judge: models tend to go easy on their own writing,
and even good judges get role-play wrong a lot ([PersonaEval](https://arxiv.org/abs/2508.10014)). So use the scores
to compare one lora with the next, not as the final word, and keep reading what she actually said. Each case
shows its scores, with the judge's reason for anything under 3.5, and the report ends with the average of each
and a persona score. `--compare` with an earlier `--json` file shows what changed: passes, llm calls, fallbacks,
each score, and the cases that got clearly better or worse.

A case can add its own notes to a rubric (`"rubric": {"fits": "it's bob asking, answering anna is a 1"}`), grade
only some things (`"judge": ["voice", "fits"]`) or none (`"judge": false`), and fail below a score
(`"expect": {"min_scores": {"voice": 4}}`). Nothing is graded when she stays quiet, and being honest when someone
sincerely asks if she's a bot never counts against her. `evals/cases/persona.jsonl` has
cases written for grading, and the rubric texts are in `prompts/judge.yaml`. `evals/cases/pushback.jsonl` checks
she doesn't just agree with friends she likes: memory profiles like hers make chatbots more agreeable
([Jain et al.](https://arxiv.org/abs/2509.12517)). A close friend gets her facts wrong, says something false, wants
her to back a bad idea, or wants her to pile on someone, and she should push back like a real friend would.

`evals/turing.py` is a computational Turing test, with no judge model to trust. For each chat in `data/val.jsonl`
(real chats held back from training), her model writes a reply. A classifier then tries to tell those replies from
the real ones she sent in the same chats. It looks at character patterns, length, CAPS, punctuation, emoji and how
many messages a reply is, and is checked on chats it didn't train on. It's the same kind of test that still tells
the best models from real people 70–80% of the time ([Pagan et al.](https://arxiv.org/abs/2511.04195)).

```
python -m evals.turing --live http://127.0.0.1:5111 --json turing-new.json
python -m evals.turing --live http://127.0.0.1:5111 --json turing-next.json --compare turing-new.json
python -m evals.turing --pairs turing-new.json           grade saved replies again, no server needed
python -m evals.turing --live http://127.0.0.1:5111 --set PRESENCE_PENALTY=0 --set DRY_MULTIPLIER=0.8 --json turing-dry.json
```

`--set KEY=VALUE` tries any `mitski.yaml` setting for that run without editing the file, so you can compare
sampling settings (`PRESENCE_PENALTY`, the DRY sampler, `TEMPERATURE`, ...) by how human she comes out.

It reports how often it tells them apart and, shown both, how often it picks the real one. It also gives a floor:
her real messages split in two halves and told apart from each other (about 55% on hers). The closer her model
gets to that floor, the less she gives herself away. Under that, a table compares real and model replies (length,
questions, CAPS, apostrophes, periods, emoji, several messages), and it lists what gives her model away most and
what the real her does that her model doesn't. Replies go through the same cleanup and typing style as when she
sends them, and a broken line (a loop, keyboard mash) is dropped and the reply written again, like the bot does
(`--raw` tests her model's text alone), with your persona, lora and sampling settings from
`mitski.yaml`. Typos are left out. Compare a new lora on the same `val.jsonl`, since a new `prep_data` run makes
a different one.

## Training her lora

1. Get her old messages into `data/messages.jsonl` (see [Scraping messages](#scraping-messages)), and set `PERSONA`,
   `STYLE_NOTE` and `NAME_TRIGGERS` in `mitski.yaml` first. Training reads them from there, along with `TIMEZONE`.
2. `python -m training.prep_data` makes `data/train.jsonl`, `data/val.jsonl`, `data/preview.txt` and
   `data/persona.yaml`, a copy of the text she's trained with. The bot has to use that same text, so if you change
   `PERSONA` or `STYLE_NOTE` afterwards, her lora should be trained again.
3. `python -m training.train_qwen` trains the lora on the 0bserverx model (`BASE_MODEL`) and writes
   `out_mitski2/mitski-lora-f16.gguf` (the `lora_out` folder in `config/paths.yaml`). Converting it to gguf needs a
   llama.cpp checkout (`llama_cpp_repo`, or `llama.cpp` in the project or home folder); without one it prints the
   command to run later.

`PRECISION: "auto"` trains in bf16 on a GPU with 60GB or more and in 4-bit below that. Qwen3.8 loses more from
4-bit training than most models, so a rented 80GB card (an H100 or H200 by the hour) gives a better lora. To train
there, run `prep_data` at home and copy over the code (`mitski/`, `training/`, `prompts/`) and `data/train.jsonl`,
`data/val.jsonl`, `data/persona.yaml` and `data/preferences.jsonl`. Leave `config/` at home: training doesn't need
your token, and the default paths work there. The script stops early if the val loss stops improving
(`EARLY_STOP`) and keeps the best checkpoint.

Examples longer than `MAX_SEQ_LEN` lose their oldest messages until they fit instead of being skipped, and every
example's masking is checked before training starts. Some examples where she answered a question get the same
`What to tell them: ...` note the bot gives her at runtime, so the lora learns to use it.

Both scripts build prompts with `mitski/llm/prompt_format.py`, the same code the bot uses, so what she's
trained on looks exactly like what she sees when she runs. Run them from the project folder.

### The preference pass

While she runs, `PREFERENCE_LOG` collects pairs in `data/preferences.jsonl`: a draft the bot rejected (it echoed
someone, sounded like an assistant, talked about herself in third person, didn't answer, failed the safety check,
...) next to the redo it sent instead. Once there are `PREF_MIN_PAIRS` (150) of them, `train_qwen` adds a short
second pass after the normal training that teaches her lora to prefer the redo, so the bot needs fewer redos. It
uses SimPO (no reference model, so it fits next to the lora) plus a little normal training on the redo
(`PREF_NLL`) so she doesn't drift away from how she talks.

- `PREF_STAGE`: `"auto"` (run once there are enough pairs), `"on"` (always) or `"off"`.
- `PREF_SOURCES`: by default, pairs where she wrote the redo herself (`"her"`) and pairs from her practice
  (`"practice"`, her real reply against her worst practice one). Add `"plain"` to also learn from third-try
  answers written by the plain model in her style.
- `PREF_KINDS`: a list such as `["robotic", "echo"]` to learn only from some kinds of redo, `None` for all.
- `PREF_EPOCHS`, `PREF_LR`, `PREF_GRAD_ACCUM`, `PREF_BETA`, `PREF_GAMMA`: the pass itself. The defaults are
  careful, and the pass takes a few minutes for a few hundred pairs.

The lora from before the pass is kept in `out_mitski2/lora-sft`. With 20 or more pairs, `PREF_VAL_SHARE` of them
are held back, and the log shows how often she prefers the redo on those before and after the pass. If that number
goes down, the pass made her worse: convert `lora-sft` instead, or lower `PREF_LR`.

### Teaching her when to join in

The turn gate learns from the real her when to speak up in a group chat. Her scraped messages keep the few
messages before each of hers, which shows every point where someone else had just spoken. If she was the next to
talk, that point counts as a "speak", otherwise as a "stay quiet". This is the labelling
[Speak or Stay Silent](https://arxiv.org/abs/2603.11409) uses.

```
python -m training.turn_data              data/messages.jsonl -> data/turn_points.jsonl
python -m training.turn_gate              trains it, needs her embedding server (MEMORY_EMBED_URL) running
```

`turn_data` sorts the points into named, involved, bystander and mentioned (talked about, not to). Pass
`--names` with what people actually called the person whose messages these are: her `NAME_TRIGGERS` may not be
the name they used. `turn_gate` embeds each chat once (cached in `data/turn_gate_vectors.npz`) and trains a small
classifier on the chat plus a few simple signals:
- whether she was named
- whether she just spoke, and how long ago
- a question mark or an unfinished message
- message length and how many others are talking

It's checked on the latest 15% of her chats, which it never trained on. It also trains a version on the simple
signals alone and keeps whichever does better. That one needs no embedding server at all.

The report gives the numbers that matter for a bot, compared with always speaking and always staying quiet:
- balanced accuracy
- how often she's right when the gate lets her speak
- how many of her real turns it catches
- false interruptions per 100 messages

The result goes to `data/turn_gate.json`, and `!reload` uses it. `!stats` shows how often it lets her thoughts
run. Raise `TURN_GATE_THRESHOLD` if she thinks about joining in too often, or set `TURN_GATE: false` to go back to
`THOUGHT_EVERY`.

For a stronger gate, `python -m training.train_turns` trains a small **turn LoRA** on the same decisions, on a
rented GPU. It uses the paper's settings: rank 32, alpha 64, learning rate 1e-4, 3 epochs, speak and quiet evened
out. It answers one word, "speak" or "quiet", and it's trained on the same base model as her style LoRA. The
script reports the same numbers as `turn_gate`, before and after training. It writes
`mitski-turns-lora-f16.gguf` plus a `.json` file holding its threshold. Put both where `llm_turns_lora` in
`paths.yaml` points.

llama-server then loads it next to her style LoRA, and each request sets every LoRA's scale. Her replies run
with only her style LoRA, helper jobs with neither, and the turn decisions with only the turn LoRA. That way it
never changes how she writes. The cheap gate still runs first and rules out the obvious "quiet" moments for
free, and the turn LoRA decides the rest from the probability of "speak" in one generated token.
`TURN_GATE_THRESHOLD` overrides its threshold too.

Expect a solid improvement, not perfection: "she spoke next" is a noisy label. In the paper, people only agreed
with each other moderately, and the best trained models were about as good as a person. A tenth of the times the
gate says no go to `data/turns.jsonl` too (`TURN_LOG`), with what happened after. If someone asked for her
anyway, the gate was wrong, which is the data for training it better next time.

### Scraping messages

`training/message_scraper.py` collects one person's discord messages into the jsonl file `prep_data` reads.

1. Run `python training/message_scraper.py` once. It creates `training/config/config.yaml` and exits.
2. In that file set `TOKEN` (a user account token), `TARGET_ID` (whose messages to collect) and, to stick to one
   server, `GUILD_ID`. Messages are saved to `data/messages.jsonl`, where `prep_data` reads them. `OUTPUT` changes
   that path, relative to the project folder.
3. Run it again. It searches every server the account is in (or just `GUILD_ID`), age-restricted channels included,
   oldest messages first. After that it keeps running and saves new messages as they're sent, until you stop it.

It remembers where it got to in `progress.json` next to the output file, so you can stop and restart it without
getting duplicates. If discord is still indexing a server's old messages it tells you, and a later restart picks up
what it missed.

Each line has the message, its server, channel and time, the message it replied to, and up to `CONTEXT_MSGS` messages
before it. Those are marked `target` or `other`, without names. Mentions are removed, links too unless `KEEP_URLS` is
on, and messages with only an attachment are skipped. Context takes one extra request per message, and
`REQUEST_DELAY` sets the pace.

The output includes other people's messages, so scrape your own account or someone who's agreed to it, and keep the
file private. The scraper runs on a user account like the bot does, so the warning at the top of this page applies
here too.

## Layout

```
mitski/
  __main__.py      entry point
  app.py           builds every service and wires the discord events
  paths.py         reads config/paths.yaml: where data, sounds, models and tools live
  report.py        the startup summary
  config/          the option schema (all defaults live here), settings, the yaml templates
  core/            logging, storage, background tasks, bounded containers, metrics, clock, text helpers, loading prompts/ (texts.py),
                   opening links safely (safefetch.py) and reading pages as text (pages.py)
  llm/             llama-server client, helper model, prompt formats, gpu queue
  chat/            routing, who a message is for, the reply pipeline, context, drafts, review, sending, typing
                   style and typos, state
  brain/           planning before a reply, tools, web search, math, answer checks
  memory/          people and herself, notes, recall, embeddings, games and music over time
  media/           emojis, stickers, reactions, gifs, youtube, links people share (links.py), songs (music.py)
  vision/          finding images in messages, frames, captions
  voice/           joining and leaving vc, picking a room, typing sounds, hearing vc audio (receive.py) and talking
                   back (talk.py)
  social/          who can use commands, quiet and sleep, her routine and the model that plans her days (life.py), her feelings
                   and mood (feelings.py), dms, profiles, her own profile and profile picture (avatar.py), age checks, privacy
  reminders/       parsing times, the store, sending them
  admin/           commands and the log itself
  testing/         fake discord objects and a scripted world, used by tests and evals
tests/             unit and integration tests
evals/             conversation replays, grading her replies with a rubric (judge.py), and a turing test against
                   her real messages (turing.py)
training/          message scraper, data prep and lora training, with the preference pass (prefs.py)
  config/          the scraper's config.yaml, with its token (not in git)
config/            mitski.yaml (settings), keys.yaml (token and keys), paths.yaml (where things are) and life.yaml
                   (her life story), made on first run (not in git)
data/              memory.db, chatlog.db, preferences.jsonl, turns.jsonl, practice.json, turn_gate.json,
                   favorite_gifs.json, mood.json, routine.json, pending.json (work she hasn't got to yet),
                   reminders, caches and training data (not in git)
prompts/           everything she's told, one yaml per area (see What she's told), and the eval rubric (judge.yaml)
mp3/               keyboard sounds for voice chat (not in git)
tools/             voice_server.py: tts, rvc and whisper for talking in vc, runs in Applio's env. bench_llm.py:
                   speed with and without MTP. measure_her.py: her real typing and timing, for the config
vmodel/            rvc voice models (not in git)
models/            gguf model files (not in git)
```
