# Her feelings

[Back to the README](../README.md)

With `FEELINGS` and `MOOD` on (the default), she reacts to people the way a person would, a bit at a time.

## How she feels about people

How she feels about each person is four things, kept with her memory of them:

- `like` (-100 to 100): how fond of them she is, from "can't stand" through neutral to "adore"
- `trust` (0 to 100): builds slowly (being consistent, keeping their word, opening up to her) and drops fast (lying,
  broken promises, fake sweet talk)
- `chemistry` (0 to 100): whether flirting feels natural with them. Always 0 with minors, and pushiness kills it
- `hurt` (0 to 100): being upset with them right now. It fades (halfway in `GRUDGE_HOURS`), faster if they apologize.
  Past `BLOCK_AT_HURT` (90) she blocks them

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

## Her mood

Her mood is a handful of emotions (happy, amused, excited, affectionate, flustered, proud, content, down, lonely,
irritated, stressed, embarrassed, bored, tired). People move them, and so does her day: exams make her stressed,
late nights tired, trips excited, a quiet few hours lonely, and some days are just a bit better or worse. Each one
fades back at its own pace (amused in minutes, stressed over hours), and only the strongest one or two show, gently,
in how she talks. `MOOD_SWING` makes her steadier or moodier.

`!mood` shows her mood and why. `!feel <who>` shows how she feels about someone and the moments behind it, and
`!feel <who> like 40`, `trust`, `chemistry`, `hurt` or `reset` sets it by hand. Her mood is kept in `data/mood.json`.
