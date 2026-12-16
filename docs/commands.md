# Commands

[Back to the README](../README.md)

Only `OWNER_ID` can use commands. Amods (`!addp`) get a few look-ups too, anywhere: `!mem` (what she remembers about them, or about anyone in the server they ask in), `!feel` (the same, for how she feels), `!mood` (her mood, without the reasons, since those can be about other people), `!stats`, `!models` and a `!help` that only lists those. In dms they only get themselves. Someone from another server, a server itself, her, or changing anything gets a short no ("not in this server", "look-up only"). Anyone else who tries
one gets no answer at all, and she doesn't chat about it either. Set `COMMAND_CHANNEL` to a channel id and they only
work in that channel; leave it at 0 and they work anywhere, dms included. The log goes to `LOG_CHANNEL`, which is a
separate option, and `LOG_POSTS: false` stops everything being posted there without forgetting which channel it is.

With `MITSKI_SELF_COMMANDS: true`, commands typed from her own account (logged in on your phone or another pc) work
the same as `OWNER_ID`'s, in the same places. Only what's typed by hand counts: anything the bot itself sends, like
its answers to commands or her chat, is never run as a command. Off by default.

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
!mute [channel id ...]      !mu     she stops doing anything in this channel (or those)
!unmute [channel id ...]    !um     she picks this channel (or those) back up
!addp <user|role id ...>    !ap     make them amods (look-ups only)
!delp <user|role id ...>    !dp     take that away again
!listp                      !lp     list the amods
!modeset <mode> <id ...>    !ms     set a server, dm, group chat or person's dms to safe, normal or unrestricted
!mode [id]                  !mo     the mode a chat is in (this one without an id)
!modes                      !ml     what each mode means, every server's mode and the dms that aren't safe
!mediafilter <level> <id ...> !mf   how filtered gifs and pictures are in a server, dm or group chat (strict, moderate, off)
!mediafilters               !mfl    what each media filter means, and the chats that have their own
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
!novoice <server ...>       !nv     servers where she never hops into vc by herself (she still joins when asked)
!yesvoice <server ...>      !yv     undo that
!listnovoice                !lnv    the servers where she doesn't hop into vc by herself
!nodelay <server ...>       !nd     servers where she answers as fast as she can: no delays, no typing, no slowing down
!yesdelay <server ...>      !yd     undo that (also !slow)
!listnodelay                !lnd    the servers where she answers as fast as she can
!pace <minutes|default> <id ...>  !rp  how long she takes to get to messages in a server, channel or dm: minutes on
                                       top of her usual pace (10, 1h), below 0 sooner (-5). default: back to the
                                       server's, or REPLY_PACE_MIN. a user id means your dms with them
!paces                      !rpl    every server, channel and dm with a reply pace of its own
!reminders                  !rem    list pending reminders (cancel <n>, clear)
!routine [redo]             !rt     what she's doing now and her plan for the next 24 hours (redo: plan today again)
!routine on|off|toggle              switch her routine on or off (saved to the config)
!busy <min> [what]          !bz     make her busy for a while, like "!busy 45 at the dentist"
!free [min]                 !fr     make her free for a while, whatever her plan says (60 min without a number)

!quiet <minutes|off> [server] !q    completely quiet in that server, or everywhere without one
!profile [refresh]          !pr     what she knows about her own discord profile (refresh: look at it again)
!wordle [status|force] [channel id] !wd  she plays today's wordle now (here, or there; force: even if she already did), or how it's gone. answers in the log, not the chat
!life [text]                !lf     her life story, or which parts of it come up for some text
!body [day <n>|reset]       !bo     how her body feels today, where she is in her cycle, move her in it or start over
!tweet [preview|now|on|off] !tw     her X account: last tweets, a preview, post one now, switch it
!pfp                        !pf     her profile picture: what it is, where it's from, when it changes next
!pfp now                            find and put on a new one right away (resets the timer)
!pfp char <name> | <from>           the character her pictures are of, like "!pfp char onikata kayoko | blue archive"
!pfp every <h> [max h]              how often she changes it: a fixed number of hours, or a random time in a range
!pfp on / off                       whether she changes it by herself
!pfp from search|danbooru           where the pictures come from
!nick <server> <name|off|auto>  !nk  her nickname in a server (her server profile only): set it, off clears it, auto
                                     lets her think one up
!mind [think|diary|read <who>|forget <id>]  !mn  what's on her mind: thoughts, goals, lessons, her read on
                                    people and her diary (think: let her think it over now)
!freezem [user id ...]      !fzm    freeze her memory of someone: she keeps what she knows and learns or changes nothing
                                    more (no ids: who's frozen)
!unfreezem <user id ...>    !ufm    let her memory of them change again
!nicks                      !nkl    her nickname in every server, and when she'll think of a new one
!sessions                   !ses    which discord app her session shows up as (SESSION_CLIENT), and any other sessions on her account that show by her name too (also !device)
!stats                      !st     uptime, reply latency (p50/p95), llm calls per reply, time per stage, fallbacks (also !status)
!models                     !mdl    the models and loras she has loaded right now and what each is for (asks the servers live)
!maintenance [servers]      !mt     pause chatting and run her memory work now (see below), servers: also look around every server
!maintenance stop|status            end it early, or see what it's doing
!practice [n]               !prac   pause chatting and practise now: what's left of today's PRACTICE_PER_DAY, or n chats
!practice stop|status               end it early, or see how far she is
!prefix [new]               !px     show or change what commands start with
!reload                     !rl     restart her: reloads her code, config, prompts and everything she runs
!shutdown                   !off    turn her off: she finishes what she's in the middle of, saves and goes offline
!help [command|group]       !h      the commands in short, or more about one command or group
```

`!reload` restarts her in place: `python -m mitski` runs her in a child process and starts her again when she
reloads, so it works from any terminal or launcher. llama-server and the voice server keep running.

`!practice` runs her practice now instead of waiting for her to rest, with chat paused the same way as
`!maintenance` (`MAINTENANCE_MAX_MIN`). It goes through what's left of today's `PRACTICE_PER_DAY` (or `!practice
10` for ten more), `PRACTICE_REPLIES` tries each, in the foreground instead of waiting for a quiet GPU. Her model,
the helper model and the preference log keep working, since that's what practice needs. It needs
`data/styles/<style>/train.jsonl` and `PREFERENCE_LOG`, and says so if either is missing.

`!shutdown` turns her off for good, without the restart: she stops picking up anything new, lets the replies she's
writing, memory notes and a downtime job she's already on finish (up to 90 seconds), leaves vc, saves and goes
offline. It doesn't run memory maintenance: work waiting for her downtime stays in `data/pending.json` for next
time. llama-server and the voice server keep running.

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
