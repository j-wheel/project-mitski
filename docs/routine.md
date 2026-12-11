# Her routine

[Back to the README](../README.md)

With `ROUTINE: true` she has a life outside discord. While she's in a lecture, at work or asleep she only checks her
phone now and then, and when she's gaming she checks it more often. With `ROUTINE_PLANNER` on (the default), her
model plans it from `ROUTINE_LIFE` in four layers, each one feeding the next:

1. Her year. About once a week she googles the academic calendar and public holidays for `ROUTINE_PLACE`, and
   works out whether it's a normal term, exams or a break, and until when.
2. Her weekly timetable. Once a semester her model writes the classes (or shifts) she has at the same time every
   week, so her Monday lectures are always on Mondays.
3. Her week. Each week it picks a few things that make the week hers, like a project deadline, dinner with
   friends or a gig it found by googling what's on.
4. Her day. Each evening it plans tomorrow in detail, from that week's plans, what she did yesterday, the weather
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
A reply pace (`!pace`) changes when she checks: a negative one has her look up to that many minutes sooner, and a
positive one adds that much time on top. Servers in `DELAY_EXCLUDE` (`!nodelay`) go further and ignore her routine completely: she's never busy, gaming or
asleep there, and never naps there by herself.
Her discord status is the same everywhere, so with `ROUTINE_PRESENCE` on it still shows invisible while she sleeps.
