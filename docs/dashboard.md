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

Operating her:

- Overview: replies and messages over the last 24 hours, GPU time, prompt cache and reply speed, a chart of the
  day, what she's doing and feeling right now, the latest activity, and buttons for maintenance, practice, replanning
  her day, reloading and shutting down
- Her day & mood: her next 24 hours as a timeline (asleep, busy, gaming, free) with her plan, how strongly she feels
  each emotion right now and why, a chart of her mood through the day, her body and where she is in her cycle, her
  drift check scores over time, her last tweets and practice. Buttons free her up, keep her busy or replan her day
- Live log: her console as it happens, filtered by level or by text (a logger like `pipeline` or `memory`, or
  anything in the line), with pause and follow
- Commands: a console that runs any of her commands like you would in Discord (`stats`, `mem anna`, `routine`,
  `blacklist add ...`), with history (up and down arrows) and a searchable list of every command. What a command says
  later, like "maintenance done", shows up there too. `!mute`, `!unmute` and `!printchat` need a Discord channel, so
  they only work there
- Servers: every server she's in, with its safety mode, how filtered her gifs and pictures are there
  (`!mediafilter`), whether she joins vc by herself, whether she sleeps there
  and whether she answers there with no delays (`!nodelay`), all changeable from the table. "channels" lists every channel by category to tick the ones she talks in, "notes"
  shows what she knows about the server, "setup" goes through anything the server still wants from her (see
  [Joining servers](#joining-servers)), "get in" opens the server's verify channels (see
  [Verify bots and gates](#verify-bots-and-gates)), and "leave" leaves it. Paste an invite at the top to have her
  join one
- Browse: every server she's in and its channels and threads, by category, the way Discord shows them, with the
  ones she talks in, age-restricted ones and read-only ones marked (channels she can't see are greyed out). Open
  one to read it as she sees it: names instead of raw mentions, pictures, embeds, replies and reactions. Scroll back
  with "load older", and write as her wherever she's allowed to: what you send goes out from her account right away.
  "reply" on a message answers that message. An open channel refreshes itself
- DMs: her DMs as they are on Discord, newest first, with pictures and files. Read any of them, scroll back with "load
  older", and write as her: what you send goes out from her account right away (Enter sends, Shift+Enter is a new
  line). Each DM has its own safety mode and gif and picture filter at the top. Open a DM with anyone by their user
  id, or with "message" on the People page. An open DM refreshes itself
- Friends & blocked: her friend requests (accept, decline or block), friends (message, open their memory, unfriend
  or block), the requests she's sent (cancel) and who she's blocked (unblock). Blocking here works like her own
  blocking: she stops seeing them and it's posted to her relay channel. The owner can't be blocked
- Stats: GPU time by job (calls, waits, run time, tokens, how often background work stepped aside) and everything
  `!stats` says
- Settings: every option in `mitski.yaml` by section, searchable, with what each one does. A change is saved to the
  file right away, keeping its comment. Most take effect immediately, some only after a reload, which the page
  offers. Tokens and API keys stay in `keys.yaml` and aren't shown. The dashboard PIN is changed here too
- Health & backups: whether each server she needs answers and how fast (Discord, her model, the helper model,
  vision, embeddings, the reranker, the voice server), when she last saved, buttons to save now and make a backup,
  a chart of her data files by size, and her recent warnings and errors in one place

Her world:

- People: everyone she knows, searchable and sortable by any column, with how she feels about them
- Memory: a browser for everything she remembers about someone: who they are to her, their profile, every fact by
  category with the older versions it replaced, what used to be true, inside jokes, open threads, every past
  conversation, and how she feels about them with what changed it. Forget any of it, add facts, set profile fields,
  write their notes now or have her rethink them. "herself" shows what she remembers about herself
- Relationships: maps of everyone she knows, in four modes. Drag things around, scroll to zoom, hover for details,
  click someone to focus on them and double-click to open their memory
  - Her & them: everyone as a living web around her. The closer and greener someone is, the more she likes them, and
    the bigger, the more they've talked to her. Dashed lines join people who come up in each other's memories, grey
    ones people who talk to each other in her channels
  - Who knows who: the people she knows and how they know each other, from what she remembers ("her best friend is
    bob", "dating cara", "can't stand dave") and who talks to whom in her chats. Lines show the kind of tie (friends,
    best friends, partners, family, school or work, a crush, exes, beef), friend groups are found by themselves and
    drawn as soft blobs, and a ★ marks her own discord friends. Click someone to see their circle: who they're linked
    to and their friends of friends. "How do … and … know each other?" shows the shortest chain between two people
  - Countries: people around the country they live in, from their profile and what they've told her, with countries
    roughly where they are on the globe. A dotted line goes to where they're originally from when that's elsewhere
  - Interests: people and the games, music, shows and other things they're into (from her notes on them), with gold
    lines between people who have the most in common. Rare things shared count for more than common ones. Click
    someone to see what they're into and who they're most alike, or an interest to see who's into it
- Words: a word cloud of what she (or anyone) says most, and a word tree: pick a word and see what comes after it, or
  before it, branching by how often. Click a word in the cloud or the tree to grow the tree from there. Below them,
  the emoji she (or anyone) uses as bubbles, bigger the more they're used. Server emoji show as their picture when
  she's in a server that has them. Drag the bubbles around and they bump into each other
- Chat history: search everything she keeps (`CHAT_HISTORY`) by text and by who said it, a heatmap of when people
  talk through the week, and messages per day

## Joining servers

On the Servers page, paste an invite (`https://discord.gg/...`, `discord.com/invite/...` or just the code) and press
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
adds rules or questions later, or you skipped something, "setup" in the server's row goes through it again, with her
current answers already ticked. If Discord refuses to show the rules or questions, the reason is shown at the top. Joining a server doesn't make her talk there: tick its channels with "channels" like any other server.

Discord limits how many servers an account can join in a short time, and joining a lot of them quickly is what gets
user accounts flagged. Join the ones you mean to.

## Verify bots and gates

Lots of servers keep new people out until they verify with a bot: a "Verify" button, a dropdown, a ✅ to react
with, an image captcha, a code to type, a `/verify` command, or a website to log in on. After joining, the dashboard
opens the server's "get in" page (it's also in each server's row), which shows the channels a new member is meant to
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
