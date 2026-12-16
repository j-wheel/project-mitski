# Dashboard

[Back to the README](../README.md)

A web page on your own PC to watch what she's doing, see her stats, run her commands and change her settings. It's
served by her own process, so there's nothing extra to install or run, and it's off until you turn it on.

## Table of Contents

- [Turning it on](#turning-it-on)
- [Logging in](#logging-in)
- [What's on it](#whats-on-it)
- [Joining servers](#joining-servers)
- [Verify bots and gates](#verify-bots-and-gates)
- [Captchas](#captchas)
- [Backups](#backups)
- [Opening it from another device](#opening-it-from-another-device)

## Turning it on

1. Set `DASHBOARD: true` in `config/mitski.yaml`.
2. Start her, or `!reload` if she's running. Her console prints where it is:

```
dashboard: http://127.0.0.1:5120/ (open it on this pc to choose its PIN)
```

3. Open that address on the PC she runs on and choose a PIN.

`DASHBOARD_PORT` changes the port (5120 by default). `DASHBOARD: false` turns it off again, and she runs the same
either way.

## Logging in

Anyone who can open the dashboard can run any of her commands, so it's behind a PIN of at least 6 characters
(letters, numbers, anything). The first visit asks you to choose it, and that only works on the PC she runs on, so
nobody else on your network can claim it first. After that, the PIN logs a browser in for 30 days, and "log out" in
the top bar ends it. You can change the PIN under Settings, which logs out every other browser.

The PIN itself is never stored. `data/dashboard.json` keeps a salted PBKDF2-SHA256 hash of it (600,000 rounds) and a
SHA-256 hash of each login session with when it runs out. That file is in `.gitignore` twice over (with `data/`, and by
name). Forgot the PIN? Delete `data/dashboard.json` and open the dashboard on her PC to choose a new one.

Five wrong guesses from one address, or twenty from anywhere, make it wait ten minutes. Other websites open in the
same browser can't use your login either: the session cookie is never sent to other sites, the dashboard only answers
on its own address, and every change needs a header other sites can't send.

## What's on it

The sidebar has eight entries. The ones with more than one part have tabs along the top, and each entry remembers
the tab you were last on. Ctrl+K (or `/`) opens a jump box from anywhere: type to jump to a page, server, channel, dm
or person, or start with `>` to run one of her commands right there (`> paces`, `> mem anna`). Old links like
`#servers`, `#browse/...` and `#dms/...` still work and land on the Discord page.

- Overview: replies and messages over the last 24 hours, GPU time, prompt cache and reply speed, a chart of the day,
  what she's doing and feeling right now, the latest activity, and buttons for maintenance, practice, replanning her
  day, reloading and shutting down. "Waiting to answer" lists the messages she's seen and hasn't answered yet, where
  they are, whether they were to her, their reply pace and when she'll get to them (right away, when she checks her
  phone, or taking her time because of the pace there). Click one to open that chat
- Console: two tabs
  - Live log: her console as it happens, filtered by level or by text (a logger like `pipeline` or `memory`, or
    anything in the line), with pause and follow
  - Commands: runs any of her commands like you would in Discord (`stats`, `mem anna`, `routine`, `paces`,
    `blacklist add ...`), with history (up and down arrows) and a searchable list of every command. What a command
    says later, like "maintenance done", shows up there too. `!printchat` needs a Discord channel, and `!mute` /
    `!unmute` need channel ids here
- Her day & mood: what's on her mind (see [Her mind](mind.md)): where her head is at, her goals, thoughts, lessons,
  her read on people with how sure she is, and her diary, with "think it over now" and "forget" on anything. Then
  her next 24 hours as a timeline (asleep, busy, gaming, free) with her plan, how strongly she feels
  each emotion right now and why, a chart of her mood through the day, her body and where she is in her cycle, her
  drift check scores over time, her last tweets and practice. Buttons free her up, keep her busy or replan her day
- Discord: her servers, channels and DMs in one place
  - The list on the left has her DMs, every server she's in with its mode, and "+ Join a server" (see
    [Joining servers](#joining-servers)). Open a server to see its channels and threads by category, with the ones
    she talks in marked "hers", muted ones, age-restricted ones (18+), read-only ones and the ones with a reply pace of
    their own (`+5m`, `-2m`). Channels she can't see are greyed out. The search box finds servers, channels and dms.
    With DMs open there's a box to message anyone by their user id
  - Open a channel or DM to read it as she sees it: names instead of raw mentions, pictures, videos, embeds, replies
    and reactions. Scroll back with "load older", and write as her wherever she's allowed to: what you send goes out
    from her account right away (Enter sends, Shift+Enter is a new line). "reply" on a message answers that message.
    An open chat refreshes itself
  - A server on its own shows how she's set up there, the channels she talks in and what she knows about the server
  - The settings card on the right changes how she acts there. For a channel: whether she talks there (her
    channels), whether it's muted, and its reply pace. For the server: its safety mode, how filtered her gifs and
    pictures are (`!mediafilter`), whether she joins vc by herself, whether she sleeps there, no delays (`!nodelay`),
    her nickname there (set it, "let her pick" or "clear") and the server's reply pace, plus "notes", "setup" (anything the server still wants from her, see
    [Joining servers](#joining-servers)), "get in" (its verify channels, see
    [Verify bots and gates](#verify-bots-and-gates)) and "leave". For a DM: its safety mode, filter and reply pace
  - Reply pace is a slider in minutes: right makes her take that much longer before she gets to messages there, left
    makes her get there up to that much sooner (she checks her phone sooner when she's busy and answers quickly).
    The middle is her usual pace. A channel without its own pace uses the server's, and a server or DM without one
    uses `REPLY_PACE_MIN`. "reset" goes back to that. It's the same as `!pace`, see
    [Commands](commands.md)
- People: three tabs
  - Everyone she knows: searchable and sortable by any column, with how she feels about them. Click someone to open
    their memory
  - Memory: everything she remembers about someone: who they are to her, their profile, every fact by category with
    the older versions it replaced, what used to be true, inside jokes, open threads, every past conversation, and how
    she feels about them with what changed it. Forget any of it, add facts, set profile fields, write their notes now,
    have her rethink them, message them or block them. "herself" shows what she remembers about herself
  - Friends & requests: her friend requests (accept, decline or block), friends (message, open their memory,
    unfriend or block), the requests she's sent (cancel) and who she's blocked (unblock). Blocking here works like her
    own blocking: she stops seeing them and it's posted to her relay channel. The owner can't be blocked
- Insights: three tabs
  - Relationships: maps of everyone she knows, in four modes. Drag things around, scroll to zoom, hover for details,
    click someone to focus on them and double-click to open their memory
    - Her & them: everyone as a living web around her. The closer and greener someone is, the more she likes them,
      and the bigger, the more they've talked to her. Dashed lines join people who come up in each other's memories,
      grey ones people who talk to each other in her channels
    - Who knows who: the people she knows and how they know each other, from what she remembers ("her best friend is
      bob", "dating cara", "can't stand dave") and who talks to whom in her chats. Lines show the kind of tie
      (friends, best friends, partners, family, school or work, a crush, exes, beef), friend groups are found by
      themselves and drawn as soft blobs, and a ★ marks her own discord friends. Click someone to see their circle:
      who they're linked to and their friends of friends. "How do … and … know each other?" shows the shortest chain
      between two people
    - Countries: people around the country they live in, from their profile and what they've told her, with countries
      roughly where they are on the globe. A dotted line goes to where they're originally from when that's elsewhere
    - Interests: people and the games, music, shows and other things they're into (from her notes on them), with gold
      lines between people who have the most in common. Rare things shared count for more than common ones. Click
      someone to see what they're into and who they're most alike, or an interest to see who's into it
  - Words: a word cloud of what she (or anyone) says most, and a word tree: pick a word and see what comes after it,
    or before it, branching by how often. Click a word in the cloud or the tree to grow the tree from there. Below
    them, the emoji she (or anyone) uses as bubbles, bigger the more they're used. Server emoji show as their picture
    when she's in a server that has them. Drag the bubbles around and they bump into each other
  - Chat history: search everything she keeps (`CHAT_HISTORY`) by text and by who said it, a heatmap of when people
    talk through the week, and messages per day
- System: two tabs
  - Health & backups: whether each server she needs answers and how fast (Discord, her model, the helper model,
    vision, embeddings, the reranker, the voice server), when she last saved, buttons to save now and make a backup,
    a chart of her data files by size, and her recent warnings and errors in one place
  - Model & GPU: GPU time by job (calls, waits, run time, tokens, how often background work stepped aside) and
    everything `!stats` says
- Settings: every option in `mitski.yaml`, with a list of sections down the side (how many settings each has, and
  how many you've changed from the default) and the settings themselves next to it, each with what it does, its
  default, a "changed" mark when it isn't the default and a "reset" button. On/off settings are switches. Search
  finds settings by name or by what they do, and "changed" / "need a reload" narrow it down. A change is saved to the
  file right away (one at a time, so quick edits never overwrite each other), keeping its comment, and she picks it
  up immediately: "saved, live now". The few she only reads when she starts (her model's server and format, the
  helper, vision, embedding and reranker servers, the dashboard's own address, the time zone, the log level and a
  couple more) are marked "reload", say "saved, after a reload" and bring up the reload button. "auto / true /
  false" settings like `NITRO` have all three to pick from. The page reloads its values each time you open it, so
  changes made with commands show up too. Tokens and API keys stay in `keys.yaml` and aren't shown. The dashboard
  PIN is changed here too

## Joining servers

On the Discord page, pick "+ Join a server" and paste an invite (`https://discord.gg/...`, `discord.com/invite/...` or just the code) and press
"Look it up". It shows the server, how many people are in it and who made the invite, before she joins anything.
"Join as her" joins it with her account, and then the page walks you through whatever the server asks of someone new,
one step at a time in the same order as the Discord app:

1. The onboarding questions asked before joining ("Are you 13 and above?", "What are your pronouns?"), one per page.
   Required ones (marked *) need an answer. Her answers are sent once the last of them is answered, because Discord
   won't take any other onboarding answers before these.
2. The rules (member verification): the rules listed with a box to agree to them, and any questions (short answers,
   paragraphs, multiple choice) to answer for her. Some servers then need a mod to approve her, and the page says so.
3. Customize community: the rest of the server's questions, which pick the channels and roles she gets. Skip it if
   you'd rather not.

The progress bar at the top shows where you are, and "back" goes back until something has been sent. If a server
adds rules or questions later, or you skipped something, "setup" in the server's settings goes through it again, with her
current answers already ticked. If Discord refuses to show the rules or questions, the reason is shown at the top.
Joining a server doesn't make her talk there: open its channels and tick "she talks here" like any other server.

Discord limits how many servers an account can join in a short time, and joining a lot of them quickly is what gets
user accounts flagged. Join the ones you mean to.

## Verify bots and gates

Lots of servers keep new people out until they verify with a bot: a "Verify" button, a dropdown, a ✅ to react
with, an image captcha, a code to type, a `/verify` command, or a website to log in on. After joining, the dashboard
opens the server's "get in" page (it's also in each server's settings on the Discord page), which shows the channels a new member is meant to
look at (verify, rules, welcome and the like, or every channel when the server only lets her see a few) the way
Discord shows them: embeds, buttons, dropdowns, reactions and the newer message layouts.

You do what a new member would, as her:

- Buttons and dropdowns: click or pick them. Disabled ones stay disabled, and menus of people, roles or channels only
  work in the Discord app.
- Reactions: click one that's already on the message to add hers, or click again to take it off.
- What the bot shows only her ("only you can see this"), like a captcha picture with buttons, a code, or "you're
  verified!", turns up under "Replies to her" right away, and its buttons work too. So do bot DMs from the last hour
  (some bots DM a captcha instead).
- Forms a bot pops up after a click ("type the code you see", "how old are you?") pop up on the dashboard to fill in.
  They stop working 15 minutes after they opened.
- Typing in the channel as her, for servers that want a code, `!verify` or "I agree".
- "/ commands" lists the slash commands she can use in the channel, with their options, to run one like `/verify`.
- Link buttons (↗) are websites (Double Counter, Bloxlink and the like). They open in your browser and need you logged
  in to Discord as her there, so read what they ask her account for before agreeing.

The top of the page shows Discord's own check for the server: a verified email, an account older than 5 minutes, 10
minutes in the server, or a verified phone, and how long is left to wait. If she still has the server's rules or
questions to answer, there's a button to go through them. Channels a bot unlocks show up after a refresh, which the
page does by itself a few seconds after each click.

Nothing here clicks, picks or types by itself: every step is yours. And while the dashboard is off, none of this is
kept.

## Captchas

Discord sometimes wants a captcha before letting an account do something, mostly when joining a server. With the
dashboard on, she doesn't give up when that happens: the captcha pops up on every open dashboard page for a person to
solve, and once it's solved she carries on. It waits 5 minutes, and "give up on it" cancels it. Nothing solves it
automatically.

Discord's captchas are made to show on Discord's own website, so the captcha might not load on the dashboard, or say
the site isn't allowed. If that happens, give up on it and do the same thing (like joining the server) from her
account in the Discord app or a browser instead. With the dashboard off, she refuses captchas like before.

## Backups

"Make a backup" on the Health page zips everything she knows into `data/backups/mitski-<date>-<time>.zip`: her
memory, chat history, feelings, routine, notes and the rest of her `.json` and `.jsonl` files. The databases are
copied safely while she's running, so there's no need to stop her first. Training data (`train.jsonl`,
`val.jsonl`, `messages.jsonl`) and the memory vectors (rebuilt by themselves) are left out. The newest 5 backups are
kept, older ones are deleted.

To restore one, shut her down (`!shutdown`), unzip it into `data/` over the files there, and start her again.

## Opening it from another device

By default it only answers on this PC (`DASHBOARD_HOST: "127.0.0.1"`). To open it from your phone or another
computer on the same network, set `DASHBOARD_HOST: "0.0.0.0"`, reload, and open `http://<this pc's local ip>:5120/`
there and log in with your PIN. Windows may ask whether to let Python through the firewall the first time. It's plain
HTTP, so only do this on a network you trust, and never forward the port to the internet.
