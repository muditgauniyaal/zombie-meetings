<p align="center"><img src="assets/logo.svg" alt="zombie-meetings" width="720"></p>

**Find the recurring meetings nobody remembers the purpose of.**

Somewhere on your calendar is a Weekly Sync that started in 2023, has nine attendees, no agenda, and a title so vague nobody can prove it is useless. That is a zombie. This tool parses your calendar export, expands recurring series over the next 4 weeks, and reports meeting hours, back-to-back chains, lunch blockers, Friday-evening crimes, no-agenda rate, estimated cost, and a kill list with reasons.

![Example card](examples/zombie-card.svg)

## Run it

Export your calendar as `.ics` (Google Calendar: Settings, Import and export, Export. Outlook and Apple Calendar export the same format.)

```bash
git clone https://github.com/muditgauniyaal/zombie-meetings
cd zombie-meetings
python3 zombie_meetings.py calendar.ics
python3 zombie_meetings.py --demo                    # fictional calendar
python3 zombie_meetings.py calendar.ics --hourly-rate 75 --weeks 8
```

Or install it:

```bash
pipx install git+https://github.com/muditgauniyaal/zombie-meetings
zombie-meetings calendar.ics --markdown
```

Python 3.10+, zero dependencies.

```text
  🧟 ZOMBIE-MEETINGS  -  next 4 weeks, 36 meetings

  Verdict: Manageable load, but zombies are feeding.
  Meeting load: 7.0 hrs/week (228 person-hours)
  Estimated cost: $11,400 at $50/person-hour

  Kill list (zombie candidates):
    [100/100] Weekly Sync - 4x, 4.0 hrs, 9 people
             recurring, running for 3+ years, no agenda, vague title
    [ 95/100] Friday Status Review - 4x, 6.0 hrs, 8 people

  Killing the list saves about 7.0 hrs/week.
```

Demo calendar is fictional. Zombie scoring: recurring, age of the series, no agenda, vague title, length, attendee count, frequency. A meeting with a real agenda and a specific title scores low, as it should.

## Privacy

Local only. There is no server, no account, no telemetry and no network call in this tool. Your calendar is read into memory, counted, and forgotten. Nothing is uploaded, stored, logged or seen by anyone but you. The only file it ever writes is a card you explicitly ask for with `--card`. Timezones in exports are read as wall-clock time, which is what you want for "is this meeting at lunch".

## Tests

```bash
python3 -m unittest discover -s tests
```

## Disclaimer

Provided "as is", without warranty of any kind. This is a small open-source tool for information and entertainment; cost figures are estimates based on the hourly rate you give it, not financial advice. The author is not responsible for anything that follows from using it: not for decisions you make, conclusions you draw, meetings you cancel, data you lose, or outcomes of any kind. You use it entirely at your own risk. Some zombies are load-bearing. Check before you cancel, and cancel kindly.

## Support

If this was useful or made you laugh, there is a tip jar at [ko-fi.com/muditgauniyaal](https://ko-fi.com/muditgauniyaal).

MIT. Roast responsibly.
