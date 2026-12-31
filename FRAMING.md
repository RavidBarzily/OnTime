# OnTime: framing

## Purpose
OnTime is a light web app without ads for buses, light rail and trains in
Israel. It shows live arrivals and says how far to trust them.

## Problem
People who rely on public transport, like my partner, often find that a line
does not come at the time shown: it arrives early or late. Some apps mark a
time in green or red, but the mark is not always accurate, and ads pop up while
people are trying to read it.

## Stakeholders
- Riders like my partner.
- Me: I build and run it.
- The lecturer, who reviews the repository.
- Benyamin Ginzburg, whose Israel public transport API supplies the live data.
- The Ministry of Transport, whose timetable files can supply the stop list.

## Constraints
- Submission is on 18 January 2027.
- Free services only.
- Built by me with AI agents.
- The source gives predictions, not confirmed arrivals.
- The API key stays on the server, answers are cached, and the API is credited.

## Definition of done
On a phone:
- A user can search for a stop and see live arrivals for buses, light rail and
  trains.
- A user can sign up, log in and save their own stops.
- Each arrival shows how reliable it is.
- Behind it there are a database, our own API and tests.
- When data is missing or the source is down, the app says so and does not
  guess.

## Turns
1. Stop search, live arrivals, and saving predictions in the background.
2. Accounts and saved stops.
3. The reliability figure.

## Out of scope
- A map and trip planning from A to B (only if time allows).
- A native mobile app.
- Ticket payment.
