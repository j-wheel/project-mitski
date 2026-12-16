from dataclasses import dataclass, field


@dataclass(frozen=True)
class Option:
    key: str
    default: object
    doc: str = ""
    choices: tuple = ()


@dataclass(frozen=True)
class Section:
    title: str
    options: tuple = field(default_factory=tuple)


SECTIONS = (
    Section(
        "basics",
        (
            Option(
                "CHANNELS", [], "channel ids she talks in (!addchannel / !delchannel / !listchannels change this live)"
            ),
            Option(
                "MUTED_CHANNELS",
                [],
                "channel ids she's muted in: she doesn't read, talk, react or do anything there (!mute / !unmute change this live)",
            ),
            Option("LOG_CHANNEL", 0, "channel id for the relay log, 0 = off"),
            Option(
                "LOG_POSTS",
                True,
                "post what she does to LOG_CHANNEL (her replies, what she looked up, memory changes...). false = "
                "nothing is posted there, but it stays her log channel: she still doesn't chat in it",
            ),
            Option("COMMAND_CHANNEL", 0, "the only channel commands work in, 0 = they work anywhere, dms too"),
            Option("COMMAND_PREFIX", "!", "what commands start with (!prefix changes this live)"),
            Option(
                "MITSKI_SELF_COMMANDS",
                False,
                "commands typed from her own account (logged in on your phone or pc) work like OWNER_ID's, in the "
                "same places. what the bot itself sends never counts as a command",
            ),
            Option(
                "BLACKLIST",
                [],
                "words and phrases she never says (!blacklist add / remove / list change this live). a reply that has one gets written again without it, and anything still left is held back. a * at the start or end matches inside longer words too",
            ),
            Option(
                "PERSONA",
                "You're hanging out in a discord server with your friends. You're friendly, easygoing and a bit funny, you have your own opinions, and you're happy to talk about almost anything. You type like a real person in chat: short, casual messages, often a few quick ones in a row, and you usually don't end messages with a period. Always stay in character.",
                "who she is: her personality, background and how she talks. rewrite this to make her your own",
            ),
            Option(
                "IDENTITY_NOTE",
                "",
                "who she always is, added to the persona every time (stay in character, no assistant talk, no owner talk). empty = the built-in one, {name} = her name",
            ),
            Option(
                "HER_AGE",
                0,
                "her age. it's in every prompt as a fact that never changes, and any reply or memory of hers that "
                "says another age is redone or dropped. 0 = not set",
            ),
            Option("HER_GENDER", "", 'her gender the same way, e.g. "girl" or "guy". empty = not set'),
            Option("HER_FROM", "", 'the country she\'s from, the same way, e.g. "Portugal". empty = not set'),
            Option("HER_CITY", "", 'the city she lives in, e.g. "Lisbon". empty = not set'),
            Option(
                "LIFE",
                True,
                "her life story in config/life.yaml (made on first run): a short core that's always in her prompt, and facts about her family, pets, uni, favourites, memories and the rest that come in when they fit what's being talked about, so she answers questions about herself the same way every time",
            ),
            Option("LIFE_FACTS", 4, "most facts from her life story that go into one reply"),
            Option(
                "LIFE_CHECK",
                True,
                "when her reply says something about her own life, her helper model checks it against her life story "
                "and she says it again if it doesn't fit",
            ),
            Option(
                "BODY",
                True,
                "how her body feels day to day: a headache or a cold now and then, getting hungry, and her cycle "
                "(BODY_CYCLE). it nudges her mood and how her day is planned, and gets a quiet line in her notes she "
                "only brings up when it fits (data/body.json)",
            ),
            Option(
                "BODY_CYCLE",
                True,
                "she has a period cycle when HER_GENDER is a woman's: mostly mild, cramps and tiredness on days 1-2, "
                "cravings, bloating and a shorter fuse the few days before. the private parts only come up in dms or "
                "with people she's close to, never with anyone under 18 around",
            ),
            Option(
                "PERSONA_ANCHOR",
                8,
                "after she's sent this many messages in a chat, a short reminder of who she is goes near the end of "
                "her notes, since models drift from their persona in long chats. 0 = off",
            ),
            Option(
                "COHERENCE_CHECK",
                True,
                "when her reply says something that could clash with what she already said in the chat, her helper "
                "model checks it holds together (no going against her own words, no sudden 180s, nothing bot-like) "
                "and she says it again if not. lying, joking and changing her mind for a reason are fine",
            ),
            Option(
                "DRIFT_CHECK",
                True,
                "every DRIFT_EVERY replies her helper model scores her last ones against who she is (voice, her facts, "
                "how human, how coherent) when the gpu is quiet. a low score brings the PERSONA_ANCHOR reminder in "
                "sooner for a few hours, with what to watch out for (!stats, data/drift.json)",
            ),
            Option("DRIFT_EVERY", 25, "how many replies between drift checks"),
            Option(
                "LLM_URL",
                "http://127.0.0.1:5111",
                "the server running her model: llama-server with any gguf model, or any openai-style api (LLM_API)",
            ),
            Option(
                "LLM_API",
                "llama-server",
                "llama-server: every feature (her loras, the turn lora, slot caching, thinking). openai: any server "
                "with an openai-style /v1/chat/completions (ollama http://127.0.0.1:11434, lm studio "
                "http://127.0.0.1:1234, vllm, koboldcpp, a hosted api with LLM_KEY in keys.yaml), without those",
                choices=("llama-server", "openai"),
            ),
            Option("LLM_MODEL", "", "the model name to ask for with LLM_API openai, empty = the server's first one"),
            Option(
                "LLM_CONTEXT",
                0,
                "her model's context in tokens, so long chats get cut to fit. 0 = ask llama-server (with LLM_API "
                "openai, 0 = don't cut)",
            ),
            Option(
                "PROMPT_FORMAT",
                "auto",
                '"auto" uses the chat template of whatever model llama-server has loaded, so any model works. or '
                'force one: "qwen" or "qwen3.8" (qwen3.x with thinking off), "qwen4" (qwen4 with thinking off), "v7" '
                '(mistral v7, like cydonia 24b), "v3" (mistral v3, like rocinante-x 12b). a trained lora needs the '
                "format it was trained with, and training follows this (qwen4 trains a qwen4 lora)",
            ),
            Option(
                "LORA_SCALE",
                1.0,
                "how strongly her lora is applied, when llama-server loads it separately (--lora mitski-lora-f16.gguf --lora-init-without-apply): her replies use it, and her helper jobs (memory notes, planning, searching, looking at images) get the plain qwen, which is much better at those. ignored if the server has no lora loaded (a merged model)",
            ),
            Option(
                "ANSWER_RETRY_LORA",
                0.6,
                "when her reply dodged a question she'd worked out the answer to, the retry runs her lora at this part of its strength, so she follows the answer better while still sounding like her",
            ),
        ),
    ),
    Section(
        "presence",
        (
            Option("ACTIVITY_TYPE", "", "playing, watching, listening, competing, or empty for none"),
            Option("ACTIVITY_TEXT", "", 'activity text, e.g. "Minecraft"'),
            Option(
                "ACTIVITY_FROM_ROUTINE",
                True,
                'with ROUTINE on, her "playing ..." shows the game her routine has her playing right now (from '
                "ROUTINE_GAMES) and nothing when she isn't gaming. ACTIVITY_TYPE and ACTIVITY_TEXT are used otherwise",
            ),
            Option("STATUS", "online", "online, idle, dnd, invisible"),
            Option(
                "TWITTER",
                False,
                "she posts on her own X (twitter) account a few times a day, from her life, her day and her mood, through X's official api (put X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN and X_ACCESS_SECRET in keys.yaml, and turn on the automated label on the account: settings, your account, account information, automation). never while she's asleep, never anyone's name, @s or links (data/twitter.json)",
            ),
            Option("TWITTER_PER_DAY", [1, 3], "how many tweets a day, [min, max]"),
            Option(
                "STATUS_AUTO",
                True,
                "her model writes her a new custom status and emoji every STATUS_AUTO_MIN minutes, a different kind "
                "each time (data/status.json). discord allows 128 characters",
            ),
            Option("STATUS_AUTO_MIN", 60, "minutes between new custom statuses"),
            Option(
                "SESSION_CLIENT",
                "web",
                'which discord app her session shows up as, the icon by her name: "web" (a browser, how she always '
                'connected), "pc" (the windows app), "mac", "linux" (the desktop app), "phone" (the iphone app), "xbox" '
                '(the console app) or "auto" (her phone when her routine has her out, SESSION_HOME at home, '
                "SESSION_GAMING while she games). one login token showing up as different devices is unusual for "
                "discord, so anything but web carries some risk of the account being flagged",
                choices=("web", "pc", "mac", "linux", "phone", "xbox", "auto"),
            ),
            Option(
                "SESSION_HOME",
                "pc",
                'with SESSION_CLIENT "auto", what she uses at home: "pc", "web", "mac" or "linux"',
                choices=("pc", "web", "mac", "linux"),
            ),
            Option(
                "SESSION_GAMING",
                "",
                'with SESSION_CLIENT "auto", what she uses while she games: "pc", "web", "mac", "linux" or "xbox". '
                "empty = the same as SESSION_HOME",
            ),
            Option(
                "SESSION_SWITCHES_PER_DAY",
                6,
                'with SESSION_CLIENT "auto", the most times a day she switches apps. each switch reconnects her',
            ),
        ),
    ),
    Section(
        "her profile: what she knows about her own discord profile, and changing her profile picture to fan art of a "
        "character (!pfp, !profile)",
        (
            Option(
                "SELF_PROFILE",
                True,
                "she knows what her own profile looks like (name, pronouns, bio, what her profile picture shows) and "
                "rereads it every few hours (data/self_profile.json)",
            ),
            Option(
                "SERVER_NICKS",
                True,
                "she sets her own nickname in servers (her server profile only, never her account name): now and then "
                "by herself, and sometimes when someone asks her to (!nick, !nicks)",
            ),
            Option("SERVER_NICK_DAYS", [10, 30], "how many days between her thinking up a new nickname in a server"),
            Option(
                "SERVER_NICK_ASK_CHANCE",
                0.6,
                "chance she changes it when someone asks her to (more if she likes them a lot, much less if she doesn't "
                "like them, always for the owner). 0 = only by herself or with !nick",
            ),
            Option(
                "AVATAR_AUTO",
                False,
                "she changes her profile picture by herself now and then, to fan art of AVATAR_CHARACTER_NAME",
            ),
            Option("AVATAR_CHARACTER_NAME", "", 'the character her profile pictures are of, e.g. "onikata kayoko"'),
            Option("AVATAR_CHARACTER_SOURCE", "", 'where the character is from, e.g. "blue archive"'),
            Option(
                "AVATAR_EVERY_H",
                [24, 72],
                "hours between changes: one number for a fixed interval, or [min, max] for a random time in between "
                "(at least 0.5)",
            ),
            Option(
                "AVATAR_FROM",
                "search",
                "where pictures come from. search: an image search through SEARCH_PROVIDER (google needs SEARCH_KEY "
                "and SEARCH_CX with image search on). danbooru: danbooru's tags (it doesn't allow AI art, so it's the "
                "surest way to get human-drawn fan art), falls back to search if it has nothing. always safe for work",
                choices=("search", "danbooru"),
            ),
            Option(
                "AVATAR_CHECK",
                True,
                "she looks at each picture first (needs VISION) and skips anything that isn't a drawing, isn't safe "
                "for work, isn't the character, or looks AI-made. AI-made pictures are also caught by their metadata, "
                "AI image sites and AI words in their titles",
            ),
        ),
    ),
    Section(
        "commands: who can run them. in chat they're just people to her, she treats them like anyone else",
        (
            Option(
                "OWNER_ID",
                0,
                "discord user id of the only person who can use the commands (AMOD gets a few look-ups). she "
                "doesn't treat them any differently in chat. 0 = nobody can",
            ),
            Option(
                "AMOD",
                [],
                "user and role ids that can use the look-up commands (!mem, !feel, !mood, !stats, !models, !help) about anyone in the server they ask in, and nothing else (!addp / !delp / !listp change this live)",
            ),
        ),
    ),
    Section(
        "away: quiet mode (!quiet: she goes completely silent in a server) and sleep mode "
        "(now and then she goes offline in a server for a couple of hours)",
        (
            Option(
                "SLEEP_MODE",
                True,
                "she sometimes goes away in a server for a while (!sleep / !wake / !sleepexclude / !listsleep)",
            ),
            Option("SLEEP_CHANCE", 0.06, "chance per hour per server that she heads off"),
            Option(
                "SLEEP_NIGHT_BOOST",
                4,
                "that chance times this late at night (1-7 in TIMEZONE), and she stays away longer",
            ),
            Option("SLEEP_HOURS", [1.5, 4], "how long she's away"),
            Option("SLEEP_MAX_PER_DAY", 1, "per server"),
            Option("SLEEP_BYE_CHANCE", 0.6, "chance she says a quick bye first, if she was just talking there"),
            Option(
                "SLEEP_EXCLUDE",
                [],
                "server ids where she never goes to sleep by herself, and where her routine's sleep doesn't count "
                "either (she stays up there)",
            ),
        ),
    ),
    Section(
        "routine: her day (sleep, classes or work, errands, friends, gaming). while she's busy she only looks at her "
        "phone now and then, so dms and pings can wait a while. !routine shows today's plan, !routine redo plans it "
        "again, !busy and !free change it",
        (
            Option("ROUTINE", False, "she has a daily routine. false = she's always available"),
            Option(
                "ROUTINE_PLANNER",
                True,
                "her model plans each day ahead from ROUTINE_LIFE, and googles her term dates, holidays and what's on "
                "where she lives (data/routine.json). false, or while the model can't be reached: the simple plan "
                "from the ROUTINE_ options below",
            ),
            Option(
                "ROUTINE_LIFE",
                "an ordinary 20-something with a weekday job, a few close friends and some hobbies, who games in the "
                "evenings now and then",
                "who she is day to day, for planning her days: age, studies or job, who she lives with, what she does",
            ),
            Option(
                "ROUTINE_PLACE",
                "",
                'where she lives, e.g. "Lisbon, Portugal": her searches and the weather for her plans use it. '
                "empty = no lookups",
            ),
            Option(
                "ROUTINE_TRIP_CHANCE",
                0.1,
                "chance per week she goes away for a few days (never during exams, and not again too soon)",
            ),
            Option("ROUTINE_TRIP_GAP_WEEKS", 6, "at least this many weeks between trips"),
            Option("ROUTINE_TRIP_DAYS", [1, 4], "how long a trip lasts, in days"),
            Option(
                "ROUTINE_SLEEP",
                ["02:00", "10:00"],
                "when she's asleep (her model keeps close to it). dms wait until morning, old pings are let go",
            ),
            Option(
                "ROUTINE_BUSY", ["11:00", "16:00"], "her long busy block on most weekdays, with a break in the middle"
            ),
            Option("ROUTINE_BUSY_WHAT", "at work", "what she's doing then, she's told \"right now you're at work\""),
            Option(
                "ROUTINE_ERRANDS",
                ["out running errands", "out with a friend", "helping out at home", "out with family"],
                "shorter things she's busy with, 25 to 120 minutes each, done by 21:30, nothing twice in a day",
            ),
            Option("ROUTINE_ERRANDS_PER_DAY", [0, 2], "how many of those a day"),
            Option(
                "ROUTINE_GAMES",
                ["Minecraft", "Valorant", "Roblox", "Stardew Valley", "League of Legends"],
                "the games she plays, written the way discord shows them. her day gets gaming sessions of these (she "
                "checks her phone more often than when she's busy, but doesn't join in by herself), and her playing "
                "status shows the one she's on",
            ),
            Option("ROUTINE_GAMES_PER_DAY", [0, 2], "how many gaming sessions a day"),
            Option("ROUTINE_LOOK_BUSY", [300, 1500], "seconds between looking at her phone while busy"),
            Option("ROUTINE_LOOK_GAMING", [60, 300], "seconds between looking at her phone while gaming"),
            Option("ROUTINE_STAY", [120, 480], "seconds she stays once she looks, and answers what's waiting"),
            Option("ROUTINE_PRESENCE", True, "her discord status follows it: invisible asleep, idle busy"),
        ),
    ),
    Section(
        'reminders ("remind me in 2h to drink water", "remind sam at 8 to start the raid")',
        (
            Option("REMINDERS", True, ""),
            Option("REMINDERS_MAX_PER_USER", 10, "pending reminders one person can ask for"),
            Option("REMINDERS_MAX_DAYS", 30, "how far ahead"),
        ),
    ),
    Section(
        "conversations",
        (
            Option(
                "NAME_TRIGGERS",
                ["mitski"],
                "saying any of these counts as talking to her, change it if you give her another name",
            ),
            Option(
                "IGNORE_USERS",
                [],
                "user ids she ignores completely (!ignoreuser / !unignoreuser / !listusers change this live)",
            ),
            Option(
                "ENGAGE_SEC",
                150,
                "after talking with someone, their next messages count as talking to her for this long..",
            ),
            Option("FOLLOWUP_BUDGET", 4, "..for up to this many replies without them pinging/replying again"),
            Option("GROUP_NAMES", True, "show who said what when several people are in what she reads"),
            Option(
                "CHIME_IN_CHANCE",
                0.35,
                'when someone she\'s chatting with says something to someone else ("gm sam"), the chance she chimes in anyway, like a friend in the group chat would. 0 = never, 1 = always',
            ),
            Option(
                "ADDRESSEE_CHECK",
                True,
                "in group chats, before sending, check that her reply fits the message she's answering. if it answers someone else's message instead, she rewrites it for the right person (or, when she joined in by herself, it goes to the message it really answers). one quick helper-model call",
            ),
            Option(
                "REPLY_BACK_CHANCE",
                0.7,
                "someone pinged/replied to her and nobody else talked since: chance she uses discord's reply back anyway (else a plain message, like people do when it's obvious who they mean)",
            ),
            Option(
                "MULTI_ANSWER",
                True,
                "someone asks a few different things, in one message or a few: she's told to answer each one, and it goes out as quick messages, one longer message, or a reply to each question, whatever fits. false = no special handling, she just replies to all of it",
            ),
            Option(
                "BRUSH_OFF_CHANCE",
                0.5,
                "someone asks for something that takes real work (a whole recipe, a guide, homework, code, a long list): "
                "chance she brushes it off her way, otherwise she gives the gist in a line. never the full thing. less "
                "with people she likes, more when she's busy or tired (needs THINKING)",
            ),
            Option(
                "PINGS",
                True,
                'she can @ping people: sometimes instead of a discord reply, and when she writes "@name" herself',
            ),
            Option(
                "PING_CHANCE",
                0.25,
                "when a few others talked in between and she has to make clear who she means: chance of an @ping instead of a discord reply. a question, a message 4+ others came after, or one that isn't their latest always gets a discord reply, so it's clear what she's answering",
            ),
        ),
    ),
    Section(
        'voice chats and calls. needs pip install -U "discord.py-self[voice]" (2.1.0+) and ffmpeg on PATH',
        (
            Option(
                "VOICE_MODE",
                "typing",
                "voice: she joins vc and picks up calls, hears what people say and talks back in her own voice (needs "
                "tools/voice_server.py running, see docs/voice.md), and her typing sounds play while she types. typing: "
                "she joins vc and picks up calls but doesn't talk, only her typing sounds play while she types in chat. "
                "off: no vc or calls at all, nothing voice related is loaded",
                choices=("voice", "typing", "off"),
            ),
            Option(
                "VOICE_JOIN_CHANCE",
                0.1,
                "chance per hour she hops into a vc with people in it (more with people she knows in it, or right after the chat talked about vc, less late at night)",
            ),
            Option("VOICE_TALK_CHANCE", 0.03, 'chance per message that talks about vc ("hop in vc") that she joins'),
            Option("VOICE_ASKED_CHANCE", 0.35, "someone asks her to join (or leave) vc"),
            Option(
                "VOICE_CALLS",
                True,
                "she picks up when someone calls her in dms or a group dm, and her typing sounds play in the call "
                "whenever she types. she never calls anyone herself. calls from ignored users ring out",
            ),
            Option("VOICE_CALL_PICKUP_SEC", [3, 12], "seconds she lets a call ring before picking up"),
            Option(
                "VOICE_SOLO_CHANCE",
                0.02,
                "chance per hour she joins an empty vc by herself while the chat is active, and waits for people",
            ),
            Option("VOICE_MIN_PEOPLE", 2, "people in a vc before she'd join it by herself"),
            Option("VOICE_STAY_MIN", [15, 75], "how long she feels like staying, in minutes (shorter late at night)"),
            Option("VOICE_COOLDOWN_MIN", 60, "after leaving, at least this long before she joins by herself again"),
            Option("VOICE_MAX_PER_DAY", 3, "times a day she joins by herself"),
            Option(
                "VOICE_EXCLUDE",
                [],
                "server ids where she never hops into a vc by herself (not at random, not because people talked about "
                "vc). she still joins when someone asks her to",
            ),
            Option(
                "VOICE_ASMR_FILE",
                "asmr.mp3",
                "in the mp3/ folder: a random part of it plays in vc while she's typing on that server",
            ),
            Option("VOICE_ASMR_VOLUME", 0.5, ""),
            Option(
                "VOICE_SERVER_URL", "http://127.0.0.1:5113", "VOICE_MODE voice: where tools/voice_server.py listens"
            ),
            Option(
                "VOICE_SPEAK_PITCH",
                0,
                "semitones the rvc model shifts the tts voice by (0 for a female tts voice, about +12 for a male one)",
            ),
            Option(
                "VOICE_SPEAK_VOICE",
                "af_heart",
                "kokoro voice the rvc model converts from (af_heart, af_bella, af_nicole, bf_emma ...)",
            ),
            Option("VOICE_SPEAK_SPEED", 1.0, "how fast she talks"),
            Option(
                "VOICE_SPEAK_CHIME",
                0.3,
                "with several people in vc: chance she answers something nobody said to her (she always answers when "
                "her name comes up or it's just her and one person, and usually when she just spoke)",
            ),
        ),
    ),
    Section(
        "joining in by herself (scales automatically with how busy a channel is)",
        (
            Option(
                "INNER_THOUGHTS",
                True,
                "she follows along with what's being said (a quick thought every THOUGHT_EVERY messages) and joins in "
                "when she really has something she wants to say, about the message that made her want to. the limits "
                "below still apply. false = she joins in after a random ACTIVE_MIN..ACTIVE_MAX messages instead",
            ),
            Option("THOUGHT_EVERY", 4, "messages from others in a channel between her thoughts (less often when busy)"),
            Option(
                "THOUGHT_MIN_MOTIVATION",
                4,
                "how much she has to want to say something (1-5) before she joins in. 3 = chattier, 5 = only when she "
                "can't not",
            ),
            Option(
                "TURN_GATE",
                True,
                "with a trained gate (python -m training.turn_gate, data/styles/<style>/turn_gate.json), a quick check on every "
                "message, learned from when the real her spoke up, decides whether her inner thoughts run at all, "
                "instead of every THOUGHT_EVERY messages. fewer model calls, and it follows her rhythm. no gate file = "
                "the old way",
            ),
            Option(
                "TURN_GATE_THRESHOLD",
                0.0,
                "how sure the gate has to be before her thoughts run, 0-1. 0 = the one picked in training. higher = "
                "she thinks about joining in less often",
            ),
            Option("ACTIVE_MIN", 10, "in a normal-paced channel she speaks up after ACTIVE_MIN.."),
            Option("ACTIVE_MAX", 30, "..ACTIVE_MAX messages from other people"),
            Option("ACTIVE_COOLDOWN", 120, "base seconds between joining in by herself"),
            Option(
                "ACTIVE_REPLY_CHANCE",
                0.3,
                "chance she uses discord's reply when the person she answers is the last one talking",
            ),
            Option(
                "LATE_GAP",
                12,
                "joining in by herself: if this many messages came in while she was typing, she doesn't send it. 0 = off",
            ),
            Option("BUSY_RATE", 6, "messages per minute that counts as a busy channel, she holds back more there"),
            Option("MAX_AMBIENT_PER_HOUR", 6, "max times per channel per hour she joins in by herself"),
        ),
    ),
    Section(
        "context",
        (
            Option(
                "CONTEXT_MSGS",
                30,
                "messages she reads when someone talks to her (pings, replies, dms). the window keeps its first "
                "message for up to 10 more, so llama-server can reuse its cached prompt, then jumps forward",
            ),
            Option("AMBIENT_MSGS", 15, "messages she reads when joining in on the general chat"),
            Option("CHAIN_DEPTH", 6, "how far back she follows a chain of replies"),
            Option("CONTEXT_GAP_MIN", 30, "ignore messages from before a silence longer than this"),
            Option(
                "NOTES_PLACEMENT",
                "end",
                'where her notes for a reply go (who she\'s answering, memories, search results, ...): "end" = just before the newest messages (best), "inline" = inside the newest message, "after" = after it (she may start repeating people), "start" = in the system prompt',
            ),
            Option(
                "SHOW_NOTES",
                False,
                "print the notes she got for each reply in the console, to see what she knew when she answered",
            ),
            Option(
                "MEANWHILE_MSGS",
                6,
                "what's been said in the channel since the message she answers, shown to her, 0 = off",
            ),
            Option(
                "CHANNEL_CONTEXT_MSGS",
                10,
                "in a conversation, she also reads this many of the channel's messages before it (the rest of the chat, not just her thread with them), so she doesn't lose what's going on",
            ),
            Option(
                "THREAD_LINKS",
                True,
                "in a busy chat (3 or more people talking) her helper model works out which earlier message each new "
                'one answers, so she reads (replying to anna: "what game...") even when nobody used discord\'s reply. '
                "each message is worked out once, about one quick call per reply in a busy chat. false = only real "
                "replies are marked",
            ),
            Option(
                "TIMEZONE",
                "",
                'for knowing what time of day it is, e.g. "Europe/London". empty = this computer\'s clock',
            ),
            Option("STALE_SEC", 180, "skip messages that waited in the queue longer than this"),
        ),
    ),
    Section(
        "feelings: how she feels about each person (like, trust, chemistry, hurt) changes how she treats them, and her "
        "own mood shifts with what happens. !mood and !feel show them",
        (
            Option(
                "FEELINGS",
                True,
                "she has feelings about people that grow or sour from how they treat her (needs MEMORY, her memory "
                "notes judge what happened). false = she treats everyone the same",
            ),
            Option("MOOD", True, "her own mood shifts with people, her day and the time, and colours how she talks"),
            Option("MOOD_SWING", 1.0, "how strongly things move her mood: 0.5 = steady, 1.5 = moody"),
            Option("LIKE_SPEED", 1.0, "how fast she warms up to people or goes off them"),
            Option(
                "LIKE_DAILY_MAX",
                15,
                "most her liking for one person can move in a day (out of 100), so nobody can flatter or bully it fast",
            ),
            Option("GRUDGE_HOURS", 18, "how long it takes her to get halfway over something someone did to her"),
            Option(
                "LEAVE_ON_READ",
                0.3,
                "chance she leaves small talk on read from people she really doesn't like (never when they need help)",
            ),
        ),
    ),
    Section(
        "memory",
        (
            Option("MEMORY", True, "remember people between conversations (data/memory.db)"),
            Option("MEMORY_NOTES", True, "a model reads chats and updates what she knows about people"),
            Option(
                "NOTES_URL",
                "",
                'helper model: writes memory notes, plans her replies, decides what to google, sums up search results. empty = the same llama-server as her chat (the plain qwen when her lora is loaded separately, best). or a separate server, e.g. "http://127.0.0.1:11434" (ollama) with NOTES_MODEL: "gemma3:4b" (faster)',
            ),
            Option("NOTES_MODEL", "", "model name for NOTES_URL (ollama / cloud)"),
            Option("NOTES_EVERY", 6, "messages to her from someone between regular memory updates.."),
            Option(
                "NOTES_MIN_GAP",
                60,
                '..but at most once per this many seconds per person. personal stuff ("im 19", "call me..") updates sooner',
            ),
            Option(
                "NOTES_IDLE_MIN",
                8,
                "when a chat goes quiet for this long, whatever's left gets noted (so short chats aren't lost)",
            ),
            Option(
                "NOTES_OVERHEAR", True, "she also learns from people she knows talking in the channel, not just to her"
            ),
            Option("NOTES_OVERHEAR_EVERY", 15, "their channel messages between those updates"),
            Option("NOTES_MAX_PER_HOUR", 40, "max memory updates per hour, all people together"),
            Option("FACTS_MAX", 40, "facts kept per person, the least important get merged or dropped first"),
            Option(
                "FACTS_IN_PROMPT",
                12,
                "how many facts she's reminded of per reply (the most relevant to what's being said)",
            ),
            Option(
                "MEMORY_THINK",
                True,
                "qwen thinks it through before writing memory notes (who said what, what's new, what changed). runs in the background and pauses whenever someone's waiting on her reply",
            ),
            Option(
                "MEMORY_THINK_TOKENS",
                1200,
                "how long it may think per memory update (it also works out how people treated her, for FEELINGS)",
            ),
            Option(
                "EPISODES_MAX",
                30,
                "past conversations she remembers in detail per person, older ones get folded into a short history",
            ),
            Option(
                "REFLECT_EVERY",
                8,
                "after this many new things about someone she rethinks who they are to her (portrait, how she is with them, inside jokes, what to avoid) and tidies their facts. 0 = never",
            ),
            Option(
                "BACKGROUND_QUIET_SEC",
                20,
                "memory work waits until she's had nothing more important to do for this long (max 3 min)",
            ),
            Option(
                "DOWNTIME",
                True,
                "the heavy memory work (rethinking people, server notes, looking things up) is saved for when she's "
                "asleep in her routine or nothing has happened for DOWNTIME_IDLE_MIN, so it never slows down her "
                "replies. false = it runs right away. rethinking someone whose memory is nearly full still runs right away",
            ),
            Option("DOWNTIME_IDLE_MIN", 20, "minutes without her model doing anything that count as resting"),
            Option(
                "DOWNTIME_MAX_WAIT_H", 12, "hours saved work waits at most, it runs anyway after that (one at a time)"
            ),
            Option(
                "MIND",
                True,
                "she thinks things over in quiet moments: herself, her life, what she wants, the people around her and why she does what she does. she keeps thoughts grounded in what happened, a few goals of her own, lessons from how things went, her read on people and a daily diary, and it colors how she talks (data/mind.json, !mind)",
            ),
            Option(
                "MIND_SALIENCE",
                25,
                "how much has to happen before she thinks it over: about a point per reply she sends, more when her notes on people change",
            ),
            Option(
                "MIND_MIN_GAP_H",
                3,
                "hours at least between two times she thinks things over (and at most a day while anything happens)",
            ),
            Option(
                "MIND_PEOPLE",
                3,
                "people she thinks about from their side each time (the ones she talked with most recently)",
            ),
            Option(
                "MIND_IN_REPLIES",
                True,
                "what's on her mind, her read on the person and her lessons go into her notes before a reply",
            ),
            Option(
                "MAINTENANCE_MAX_MIN",
                60,
                "longest !maintenance keeps chat paused. after that she's back while it finishes in the background, "
                "stepping aside for her replies. 0 = paused until it's done (!maintenance stop ends it any time)",
            ),
            Option(
                "PRACTICE",
                True,
                "while she rests (DOWNTIME) with nothing else to do, she practises on her old chats (data/styles/<style>/train.jsonl): "
                "she writes a few replies, a checklist scores how human each one reads, and her real reply next to "
                "her worst one goes to data/styles/<style>/preferences.jsonl for the preference pass in training. needs "
                "PREFERENCE_LOG. data/styles/<style>/val.jsonl is never used, so the turing test stays fair",
            ),
            Option("PRACTICE_PER_DAY", 30, "most chats she practises on in a day"),
            Option("PRACTICE_REPLIES", 3, "replies she writes for each chat she practises on"),
            Option(
                "MEMORY_EMBED_URL",
                "",
                'optional: an embedding model so she finds memories by meaning ("my dog" -> "has a golden retriever"), not just shared words. a second llama-server with Qwen3-Embedding-0.6B: llama-server -m Qwen3-Embedding-0.6B-Q8_0.gguf --embedding --pooling last -ngl 99 -c 8192 -ub 8192 --port 5112 then "http://127.0.0.1:5112". empty = keywords + tags',
            ),
            Option("MEMORY_EMBED_MODEL", "", "model name, only for ollama/cloud"),
            Option(
                "MEMORY_EMBED_DIMS",
                512,
                "qwen3-embedding vectors can be cut down to this (smaller cache, same quality). 0 = keep all",
            ),
            Option(
                "CHAT_HISTORY",
                True,
                "she also keeps the actual messages of the chats she's in (data/chatlog.db, never from ignored or "
                "opted-out people) and searches them when someone brings up something from before, next to her notes. "
                "her notes can miss things, the messages don't",
            ),
            Option("CHAT_HISTORY_DAYS", 180, "how long she keeps those messages, 0 = until there are 300k of them"),
            Option(
                "RERANK_URL",
                "",
                "optional: a reranker that sorts what she remembers by how well it fits what's being talked about, "
                "before it goes into her prompt. llama-server -m qwen3-reranker-0.6b-q8_0.gguf --reranking --device none "
                '--port 5114, then "http://127.0.0.1:5114". empty = off',
            ),
            Option(
                "SELF_NOTES",
                True,
                "remember what she says about herself, so her backstory stays consistent (data/memory.db)",
            ),
            Option("SELF_MAX", 30, "facts kept about herself"),
            Option(
                "SERVER_NOTES",
                True,
                "she also remembers things about each server she's in (what it's about, the regulars' running jokes, "
                "events, what people there are into), from its channels and what's said (data/servers.json)",
            ),
            Option("SERVER_NOTES_EVERY", 150, "messages in a server between those updates (at most one every 6 hours)"),
            Option(
                "SERVER_STUDY_DAYS",
                7,
                "every this many days she looks around a whole server while she rests: rules and announcement "
                "channels read properly, the rest only glanced at. 0 = never",
            ),
            Option(
                "LOOK_UP_INTERESTS",
                True,
                "when someone she knows is into something she doesn't know (a band, a game, a show), she googles it "
                "once in the background and remembers what it is (data/knowledge.json, needs a SEARCH provider)",
            ),
            Option("LOOK_UP_PER_HOUR", 6, "most of those lookups in an hour"),
        ),
    ),
    Section(
        "profiles (what people are playing, listening to and doing, from their discord presence)",
        (
            Option(
                "PROFILES", True, "she sees what people are playing/listening to, their custom status, roles, join date"
            ),
            Option(
                "PROFILE_TRACK",
                True,
                "remember what people play (and how long), listen to, watch and their statuses (only people she's talked to)",
            ),
            Option(
                "PROFILE_READ",
                True,
                "she reads the discord profile of people she talks to (bio, pronouns, connected accounts) once a day "
                "and keeps it with what she knows about them, so she gets a picture of who they are. shares "
                "AGE_CHECK_BIOS_PER_HOUR",
            ),
        ),
    ),
    Section(
        "reactions & stickers",
        (
            Option("REACTIONS", True, "she adds reactions to messages"),
            Option("REACT_CHANCE", 0.2, "chance she also reacts to a message she's answering"),
            Option(
                "REACT_INSTEAD_CHANCE",
                0.5,
                'chance she only reacts to short stuff like "lol", "ty", "gn" instead of replying',
            ),
            Option("AMBIENT_REACT_CHANCE", 0.2, "chance she reacts to a random message in chat"),
            Option("MAX_REACTIONS_PER_HOUR", 30, "per channel"),
            Option("STICKER_CHANCE", 0.08, "chance she sends one of the server's stickers after a reply, 0 = never"),
            Option("EMOJI_HINT_MAX", 25, "how many of the server's emojis she's told about (most used first)"),
        ),
    ),
    Section(
        "looking stuff up",
        (
            Option(
                "SEARCH_PROVIDER", "ddg", 'ddg (free, no key, pip install ddgs), searxng, brave, google, or "" for off'
            ),
            Option(
                "SEARXNG_URL",
                "http://127.0.0.1:8888",
                "your searxng instance (enable the json format in its settings.yml)",
            ),
            Option("SEARCH_MAX_PER_HOUR", 30, "max searches per hour"),
            Option(
                "SEARCH_READ_PAGES",
                True,
                "after googling she opens the top 3 results and reads the parts of the pages that fit the question "
                "best (picked by the reranker or embeddings when they're on), not just the snippets. pages are only "
                "ever read as text, the same careful way as READ_LINKS",
            ),
            Option(
                "SKIP_LOOKUP_CHANCE",
                0.25,
                "chance she doesn't bother googling something she doesn't know and just says so, like anyone would. "
                "never when they ask her to look it up",
            ),
            Option(
                "THINKING",
                True,
                "before answering questions/requests she works out what they want and checks things first (search, weather, time, math, a closer look at a picture, what she knows about someone)",
            ),
            Option(
                "THINK_ALWAYS",
                True,
                'think about every real message to her (false = only questions/requests). tiny ones like "hi mitski" or "lol" are skipped either way, and follow-ups are always checked for who they\'re for',
            ),
            Option("WEATHER", True, "weather + time anywhere, from open-meteo.com (free, no key)"),
            Option("WEATHER_UNITS", "metric", "metric or imperial"),
            Option("YOUTUBE", True, "read titles of youtube links people send, and summarize the newest one"),
            Option(
                "READ_LINKS",
                True,
                "she opens links people send her and reads what the page is (title, description, a short summary). "
                "careful: only normal web pages, read as text into memory, nothing is ever downloaded, saved or run. "
                "files, downloads, ip loggers, lookalike domains, bare ips and private/local addresses are never "
                "opened, she just knows she didn't open it. opening a link shows the site your ip, like any browser",
            ),
            Option("READ_LINKS_PER_HOUR", 20, "most links she opens in an hour"),
            Option(
                "MUSIC_INFO",
                True,
                "for spotify and apple music links and songs on youtube she looks up the song: lyrics (lrclib.net, "
                "free), bpm, album and year (deezer, free), and its tags and a short blurb with LASTFM_KEY",
            ),
            Option(
                "YT_TRANSCRIPT_CHARS",
                6000,
                "how much of a transcript she reads (pip install youtube-transcript-api), 0 = titles only",
            ),
        ),
    ),
    Section(
        "seeing images, gifs, stickers and videos (pip install pillow, ffmpeg on PATH is optional for videos)",
        (
            Option("VISION", True, "look at what people send and describe it to her"),
            Option(
                "VISION_URL",
                "",
                'vision model server, empty = same as LLM_URL (qwen3.8 sees images itself: start llama-server with --mmproj mmproj-F16.gguf). or a separate one, e.g. "http://127.0.0.1:11434" with VISION_MODEL: "gemma3:4b"',
            ),
            Option(
                "VISION_MODEL", "", 'model name, needed for ollama/cloud apis (e.g. "gemma3:4b"), not for llama-server'
            ),
            Option("VISION_MAX_PER_MSG", 3, "max images/gifs/stickers she looks at per message"),
            Option(
                "VISION_MAX_PER_HOUR",
                0,
                "max images/gifs/stickers she looks at in chat per hour, 0 = no limit (fine when self-hosted)",
            ),
            Option(
                "VISION_INDEX_PER_HOUR",
                30,
                "the background sticker scan has its own limit, and waits while she's chatting",
            ),
            Option("VISION_MAX_MB", 10, "skip files bigger than this"),
            Option(
                "VISION_MAX_SIDE", 896, "images get shrunk to this many pixels on the longest side before she looks"
            ),
            Option("VISION_FRAMES", 4, "frames sampled from gifs, animated stickers and videos"),
            Option(
                "VISION_TOKENS",
                400,
                "how long a description may be (a closer look when someone asks gets twice this). one that runs out "
                "keeps its whole sentences",
            ),
            Option("VISION_CONTEXT_MSGS", 8, "how many of the newest messages she reads get looked at"),
            Option(
                "VISION_INDEX_STICKERS",
                True,
                "slowly look at the stickers of servers she talks in, so she picks better ones",
            ),
        ),
    ),
    Section(
        "generation (qwen's recommended settings with thinking off)",
        (
            Option("TEMPERATURE", 0.7, ""),
            Option(
                "UNRESTRICTED_HEAT",
                0.15,
                "added to TEMPERATURE for her replies in unrestricted chats (!modeset), so she's wilder and less "
                "predictable there. never with a minor around. 0 = same as everywhere",
            ),
            Option("TOP_P", 0.8, ""),
            Option("TOP_K", 20, ""),
            Option("MIN_P", 0.0, ""),
            Option("PRESENCE_PENALTY", 1.5, "stops her repeating herself. if her wording gets odd, try 0.5-1.0"),
            Option("REPEAT_PENALTY", 1.0, ""),
            Option(
                "DRY_MULTIPLIER",
                0.0,
                "the DRY repetition sampler, for her replies only: it pushes back on repeating a run of words she just "
                'wrote (a "HI HI HI ..." loop 50 long), but leaves short repeats alone ("😭😭😭", "NO NO NO"), unlike '
                "PRESENCE_PENALTY, which counts any word used twice. 0 = off, 0.8 is a common setting",
            ),
            Option("DRY_ALLOWED_LENGTH", 4, "how many tokens can repeat before DRY starts pushing back"),
            Option("DRY_BASE", 1.75, "how fast DRY pushes harder as a repeat gets longer"),
            Option("MAX_TOKENS", 1000, "max tokens per reply"),
            Option("MAX_LINES", 8, "max separate messages per reply (most of her replies are much shorter)"),
            Option(
                "LONG_REPLIES",
                True,
                "now and then she writes a longer reply when the moment calls for it: explaining something, advice, "
                "a story, someone going through something. her planner decides (THINKING), and never while she's "
                "busy or asleep. false = always short",
            ),
            Option("LONG_REPLY_COOLDOWN_MIN", 10, "at least this long between longer replies in the same channel"),
            Option("STRIP_PERIODS", True, 'remove a single "." at the end of messages (keeps "...")'),
            Option("DROP_UNKNOWN_EMOJIS", True, "remove :emoji_names: she can't actually use"),
            Option(
                "NITRO",
                False,
                "does her account have nitro? true: she uses emojis (animated too) and stickers from every server she's in, anywhere, in her messages and reactions (where the server allows external emojis/stickers). false: only the emojis and stickers of the server she's in, no animated emojis",
                choices=("auto",),
            ),
            Option(
                "REPLY_PING",
                True,
                "ping people when she uses discord's reply. \"auto\" = when others talked in between (so it's clear "
                "who she means), otherwise REPLY_PING_CHANCE",
                choices=("auto",),
            ),
            Option(
                "REPLY_PING_CHANCE",
                0.0,
                'with REPLY_PING "auto": chance her discord reply pings them anyway when nobody else talked in '
                "between. 0 = never, 1 = always",
            ),
        ),
    ),
    Section(
        "how she types (applied to every message right before it's sent)",
        (
            Option(
                "SLANG",
                0.3,
                "how much she abbreviates (you -> u, because -> bc, i don't know -> idk, right now -> rn, ...). 0 = off, 1 = max",
            ),
            Option(
                "LOWERCASE", True, "everything lowercase, except words she writes in CAPS for emphasis (LMAO, WHAT)"
            ),
            Option("NO_APOSTROPHES", 0.3, "chance a reply skips apostrophes (im, dont, thats)"),
            Option("SPLIT_CHANCE", 0.5, "chance a long line with a few sentences becomes a few quick messages"),
            Option("STRETCH_CHANCE", 0.05, 'chance she stretches the last word of a message ("sooo", "pleaseee")'),
            Option("FLAIR_CHANCE", 0.0, "chance she ends a lighthearted reply with ~ >.< :3 or hehe"),
            Option(
                "TYPO_CHANCE",
                0.04,
                "chance a message gets one small typo (a neighbouring key, two letters swapped, a missed or doubled "
                "letter), a bit more in long messages. never in links, mentions, emojis or CAPS. 0 = never",
            ),
            Option("TYPO_FIX_CHANCE", 0.5, "chance she fixes the typo shortly after"),
            Option(
                "TYPO_STAR_CHANCE",
                0.4,
                'when she fixes one: chance she sends a quick "*word" instead of editing the message (only if it\'s '
                "still her latest message there, otherwise she edits)",
            ),
            Option("TYPO_FIX_DELAY", [3, 12], "seconds after sending before she fixes it"),
            Option(
                "STYLE_NOTE",
                "Type like a regular person on discord: short, casual messages, some slang and abbreviations are fine, not uptight.",
                'reminder in her notes for every reply, "" = off',
            ),
        ),
    ),
    Section(
        "realism",
        (
            Option("READ_DELAY", [1.0, 4.0], "base seconds before she starts typing"),
            Option("READ_CPS", 25, 'reading speed, longer messages take longer to "read"'),
            Option("TYPING_CPS", 9, "typing speed, characters per second"),
            Option("DEBOUNCE_SEC", 4, "wait until someone stops sending/typing before answering them"),
            Option(
                "DEBOUNCE_UNFINISHED_SEC",
                6,
                'extra seconds she waits when their last message looks unfinished ("wait", "ok so", ending in "and", '
                '"but" or a comma), so she doesn\'t answer half a thought. 0 = off',
            ),
            Option("DISTRACTED_CHANCE", 0.15, "sometimes she takes a while (dms and joining in only)"),
            Option("DISTRACTED_DELAY", [15, 60], "seconds"),
            Option(
                "QUICK_REPLY_CHANCE",
                0.45,
                "in a live back-and-forth (she's been talking with them, or spoke there in the last 2 minutes), chance "
                "she answers quickly this time: her read delay and wait are cut to a fraction. out of the blue it's a "
                "third of this. 0 = always her usual pace",
            ),
            Option(
                "DELAY_EXCLUDE",
                [],
                "server ids where she answers as fast as she can: no reading or typing delays, no typing indicator, "
                "no waiting for people to finish, no slowing down in busy chats, no being busy or asleep by her "
                "routine. dms stay as they are",
            ),
            Option(
                "REPLY_PACE_MIN",
                0.0,
                "minutes she waits on top of her usual pace before she gets to a message, everywhere that has no "
                "pace of its own (!pace, or the slider on a server, channel or dm in the web UI). below 0 she gets "
                "there up to that much sooner: she checks her phone sooner when she's busy and answers quickly. "
                "0 = her natural pace. DELAY_EXCLUDE servers ignore it",
            ),
            Option(
                "REPLY_PACE_RANGE",
                [-30, 120],
                "the lowest and highest pace !pace and the web UI's slider allow, in minutes",
            ),
        ),
    ),
    Section(
        "gifs (giphy, tenor's api was shut down in june 2026)",
        (
            Option("GIF_CHANCE", 0.1, "chance she sends a gif after a reply"),
            Option(
                "MEDIA_FILTER",
                "strict",
                "how filtered her gifs and the pictures she posts are, unless a server or dm has its own (!mediafilter, "
                'the web UI): "strict" = gifs up to pg and safe search strict, "moderate" = pg-13 and safe search '
                'moderate, "off" = no filter, nsfw included, wherever ADULT_CONTENT allows explicit stuff and nobody '
                "in the chat is a minor. safe-mode chats are always strict, and off becomes moderate anywhere else",
                choices=("strict", "moderate", "off"),
            ),
            Option(
                "IMAGES",
                True,
                "she can post pictures she finds online (with SEARCH_PROVIDER), with a message or on their own, when "
                "a picture really adds something",
            ),
            Option("IMAGES_PER_HOUR", 6, "most pictures she posts in an hour"),
            Option(
                "IMAGE_CHANCE",
                0.05,
                "chance she thinks about posting a picture or a meme of her own after a reply (she only does when one "
                "would really land). 0 = only when someone asks for one",
            ),
            Option(
                "PICTURE_SKIP_CHANCE",
                0.2,
                "chance she can't be bothered to find a picture someone asks for and says so like a person would "
                '("later", "google it lol"). never when they ask again',
            ),
            Option(
                "SHOW_CHANCE",
                0.35,
                "when she's talking about something a picture would show (an animal, a place, food, a character), "
                "chance she drops one instead of only describing it. 0 = only when asked",
            ),
            Option(
                "PICTURE_SPACING_MIN",
                15,
                "minutes between pictures she posts in a channel on her own (asked-for pictures don't wait)",
            ),
            Option(
                "MEMES",
                True,
                "when she posts something on her own she can also make a meme: a meme template with her own top and "
                "bottom caption (needs pillow). the caption goes through the same checks as her messages",
            ),
            Option(
                "MEME_FONT",
                "impact.ttf",
                "font for her memes: a font file or a name your system knows. falls back to a plain bold font",
            ),
            Option(
                "IMAGE_CHECK",
                True,
                "she looks at each picture with her vision model before posting it and skips any with nudity, sexual "
                "content, gore or graphic violence. where her media filter is off (nsfw allowed), adult nudity and "
                "sexual content pass, and those pictures are always checked, even with this off. with this on and no "
                "vision model she posts no pictures",
            ),
            Option("GIF_STYLE", "", 'added to every gif search, e.g. "anime". empty = nothing added'),
            Option(
                "GIF_UPLOAD",
                True,
                'where she can\'t embed links (no "embed links" permission) but can attach files, she uploads the gif as a file instead. false = no gifs there. without either permission she never sends gifs there',
            ),
            Option(
                "GIF_FAVORITES",
                True,
                "she has favourite gifs on her account like anyone (the star in discord's gif picker): she saves gifs "
                "she enjoys and picks from them when she sends one. works without a GIPHY_KEY too",
            ),
            Option(
                "GIF_FAVORITE_SHARE",
                0.7,
                "when she sends a gif, chance she looks through her favourites first (she only uses one if it fits)",
            ),
            Option(
                "GIF_SAVE_CHANCE",
                0.25,
                "when someone posts a gif she laughs at or reacts to with a laugh or love emoji, chance she saves it",
            ),
            Option("GIF_SAVES_PER_DAY", 3, "most gifs she saves in a day"),
            Option("GIF_FAVORITES_MAX", 100, "she stops saving new ones once she has this many favourites"),
        ),
    ),
    Section(
        "games",
        (
            Option(
                "WORDLE",
                False,
                "once a day she plays the Wordle activity in one of her channels, by herself, in a real browser "
                "logged in as her (pip install playwright, then: python -m playwright install chromium). !wordle "
                "plays now, !wordle status shows how it went",
            ),
            Option(
                "WORDLE_CHEAT",
                False,
                "she looks up today's answer online before playing. off = she works it out herself from the colours, "
                "as well as she can",
            ),
            Option("WORDLE_CHANNELS", [], "channel ids she may play in, empty = any of her CHANNELS"),
            Option("WORDLE_HOURS", [10, 23], "the hours of the day (her TIMEZONE) she plays in, from and until"),
            Option("WORDLE_COMMENT", True, "after playing she says something about how it went"),
            Option(
                "WORDLE_HEADLESS",
                True,
                "the browser runs out of sight. false = you can watch it play (and see where it gets stuck)",
            ),
        ),
    ),
    Section(
        "dms she starts herself",
        (
            Option("DM_ENABLED", False, "she starts dms by herself with anyone she's been chatting with"),
            Option("DM_ENABLED_FRIEND", False, "she starts dms by herself, but only with people on her friends list"),
            Option("DM_MIN_EXCHANGES", 4, "replies between her and someone in a server.."),
            Option("DM_WINDOW_MIN", 20, "..within this many minutes before she might dm them"),
            Option("DM_CHANCE", 0.25, "chance she dms them once they qualify"),
            Option("DM_DELAY", [60, 300], "seconds she waits before sending the dm"),
            Option("DM_COOLDOWN_H", 24, "min hours between dms she starts with the same person"),
            Option(
                "DM_KEEP_PROMISES", False, 'if she says she\'ll dm someone (or agrees to "dm me"), she actually does'
            ),
            Option("DM_PROMISE_DELAY", [20, 90], "seconds before she follows through"),
            Option("DM_PROMISE_COOLDOWN_MIN", 30, "min minutes between kept promises to the same person"),
            Option(
                "DM_CATCH_UP",
                True,
                "when she comes online, she answers dms that came in while she was offline (where they messaged "
                "last), newest first and a minute or so apart, instead of leaving them on read. message requests "
                "she never answered are left alone",
            ),
            Option("DM_CATCH_UP_HOURS", 48, "only dms from the last this many hours"),
            Option("DM_CATCH_UP_MAX", 10, "most dms she catches up on when she comes online"),
            Option(
                "FRIEND_ACCEPT",
                True,
                "she accepts incoming friend requests by herself, one at a time, including ones that came in while "
                "she was offline. requests from bots, ignored users and anyone she knows is a minor are left alone",
            ),
            Option("FRIEND_ACCEPT_DELAY", [20, 300], "seconds after a friend request before she accepts it"),
            Option(
                "BLOCKING",
                True,
                "when she tells someone she's blocking them (and isn't joking), she really blocks them on discord. "
                "anyone blocked, by her or by hand, is ignored like IGNORE_USERS. never the OWNER_ID account "
                "(!block / !unblock / !blocked)",
            ),
            Option(
                "BLOCK_AT_HURT",
                90,
                "with BLOCKING and FEELINGS on, she blocks anyone who hurts her past this (0-100, see !feel), a little "
                "while after. anyone already past it is blocked when she starts, one at a time. unblocking someone "
                "lets go of the worst of it. 0 = off",
            ),
        ),
    ),
    Section(
        "safety and privacy",
        (
            Option(
                "SAFETY_REVIEW",
                True,
                "in safe servers (!modeset, !modes), her notes model double-checks each reply for flirting, threats "
                "and meanness the word lists can't see. one small model call per reply",
            ),
            Option(
                "ADULT_CONTENT",
                "nsfw_channels",
                'where flirting may get explicit: "nsfw_channels" = only in channels Discord marks age-restricted '
                '(18+), "all_channels" = any server channel regardless of NSFW status, '
                '"never" = nowhere. DMs never count, and detected minors are always excluded',
                choices=("never", "nsfw_channels", "all_channels"),
            ),
            Option(
                "AGE_CHECK",
                True,
                'she reads people\'s roles and names for signs they\'re under 18 (an age, a range, "minor", "-18") '
                "and never gets explicit with them, anywhere",
            ),
            Option(
                "AGE_CHECK_BIOS",
                True,
                "also read the whole profile of people she talks to (bio, server bio, pronouns, game collection, "
                "badges, connections...), one profile lookup a day each",
            ),
            Option(
                "AGE_ASSUME_MINOR",
                True,
                "anyone who hasn't shown they're an adult (said their age, an age of 18+ in their bio, server bio, "
                "pronouns or roles, or one she remembers) counts as under 18 for everything age-gated: explicit "
                "content, flirting and romance, starting dms and accepting friend requests",
            ),
            Option("AGE_CHECK_BIOS_PER_HOUR", 20, "most profile lookups she does in an hour"),
            Option(
                "MEMORY_OPTOUT",
                [],
                "user ids she keeps no memory about (!forgetme / !rememberme change this live for whoever has OWNER_ID, edit this list for anyone else)",
            ),
            Option(
                "MEMORY_RETENTION_DAYS",
                180,
                "she forgets people she hasn't talked to in this many days, 0 = never",
            ),
            Option(
                "PREFERENCE_LOG",
                True,
                "when a draft of hers is turned down (robotic, playing the AI game, doing the work, didn't answer, ...) "
                "and the redo passes, she keeps both with the chat they were for (data/styles/<style>/preferences.jsonl), so "
                "training/train_qwen.py can teach her lora to write the good one the first time. never with minors or "
                "opted-out people",
            ),
            Option(
                "TURN_LOG",
                True,
                "every time her inner thoughts (INNER_THOUGHTS) decide whether to join a chat, she keeps the chat, the "
                "thought and the choice with what happened in the next 5 minutes: did she say something, did anyone "
                "answer or react, did someone ask for her when she stayed quiet (data/turns.jsonl). it's for teaching "
                "her when to join in later. never with minors or opted-out people",
            ),
        ),
    ),
    Section(
        "dashboard: a web page on this pc to watch her, change her settings, run commands and run her discord account "
        "(see docs/dashboard.md)",
        (
            Option(
                "DASHBOARD",
                False,
                "serve her dashboard while she runs (the link is in the console when she starts). the first time, "
                "open it on this pc to choose its PIN, at least 6 characters, kept only as a salted hash in "
                "data/dashboard.json",
            ),
            Option(
                "DASHBOARD_HOST",
                "127.0.0.1",
                "where it listens. 127.0.0.1 = only this pc. 0.0.0.0 = other devices on your network too (they "
                "still need the PIN)",
            ),
            Option("DASHBOARD_PORT", 5120, "its port: http://127.0.0.1:5120"),
        ),
    ),
    Section(
        "advanced",
        (
            Option("VOICE_CHECK_SEC", 45, "seconds between her checks of whether to join or leave a vc"),
            Option("SLEEP_CHECK_SEC", 300, "seconds between her checks of whether to head off in a server"),
            Option(
                "MEMORY_EMBED_QUERY_PREFIX",
                None,
                "instruction put before memory searches, null = the one qwen3-embedding expects",
            ),
            Option(
                "LLM_TIMEOUT_SEC",
                60.0,
                "longest a single model call may take before it's given up on (background memory work gets 3x this)",
            ),
            Option(
                "LLM_PAUSE_AFTER",
                3,
                "failed model calls in a row before she stops trying for a while (background work doesn't count)",
            ),
            Option("LLM_PAUSE_SEC", 60.0, "how long she waits before trying the model again after that"),
            Option(
                "LOG_LEVEL",
                "INFO",
                "console log level: TRACE, DEBUG, INFO or WARNING. TRACE also shows how she thinks: the whole prompt "
                "and answer of every model call (her replies, inner thoughts, plans, memory notes, checks, what she "
                "sees in images), so it's very long",
                choices=("trace", "debug", "info", "warning"),
            ),
            Option(
                "PRINTCHAT_BROWSER",
                "",
                "chrome, edge or chromium that !printchat prints the pdf with (full path). empty = find one",
            ),
            Option("METRICS_WINDOW", 200, "replies kept for the latency numbers in !stats"),
        ),
    ),
)

SECRETS = (
    Option("TOKEN", "", "your discord token"),
    Option("LLM_KEY", "", "api key for LLM_URL, only for hosted apis (LLM_API: openai)"),
    Option("GIPHY_KEY", "", "free key from developers.giphy.com, empty = no gifs"),
    Option("SEARCH_KEY", "", "api key for brave / google search"),
    Option("SEARCH_CX", "", "google programmable search engine id"),
    Option("YOUTUBE_KEY", "", "optional youtube data api key"),
    Option("X_API_KEY", "", "X (twitter) app api key, for TWITTER"),
    Option("X_API_SECRET", "", "X app api key secret"),
    Option("X_ACCESS_TOKEN", "", "access token of her X account (read and write)"),
    Option("X_ACCESS_SECRET", "", "access token secret of her X account"),
    Option("LASTFM_KEY", "", "free key from last.fm/api/account/create, adds tags and a blurb to MUSIC_INFO"),
    Option("NOTES_KEY", "", "api key for NOTES_URL, only for cloud apis"),
    Option("VISION_KEY", "", "api key for VISION_URL, only for cloud apis"),
    Option("MEMORY_EMBED_KEY", "", "api key for MEMORY_EMBED_URL, only for cloud apis"),
    Option(
        "WEB_PROXY",
        "",
        "proxy for everything she opens on the web (links, pages, images, gifs, searches), so sites never see your "
        "ip: socks5://user:pass@host:1080 or http://user:pass@host:8080. empty = straight from this pc. discord, "
        "your own servers and X stay direct. if it's down, those lookups fail instead of going around it",
    ),
)

OPTIONS = {o.key: o for s in SECTIONS for o in s.options}
SECRET_KEYS = tuple(o.key for o in SECRETS)
NEEDS_RELOAD = frozenset(
    k
    for k in (
        "LOG_LEVEL",
        "PROFILES",
        "DASHBOARD",
        "DASHBOARD_HOST",
        "DASHBOARD_PORT",
        "TIMEZONE",
        "METRICS_WINDOW",
        "BACKGROUND_QUIET_SEC",
        "LLM_URL",
        "LLM_API",
        "LLM_MODEL",
        "LLM_CONTEXT",
        "PROMPT_FORMAT",
        "LORA_SCALE",
        "NOTES_URL",
        "NOTES_MODEL",
        "VISION_URL",
        "VISION_MODEL",
        "MEMORY_EMBED_URL",
        "MEMORY_EMBED_MODEL",
        "MEMORY_EMBED_DIMS",
        "MEMORY_EMBED_QUERY_PREFIX",
        "RERANK_URL",
        "RERANK_MODEL",
        "VOICE_ASMR_FILE",
        "VOICE_ASMR_VOLUME",
    )
    if k in OPTIONS
)
ID_LISTS = frozenset({"WORDLE_CHANNELS"})
