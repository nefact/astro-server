# Date-only birth and solar-return boundary
This change is stacked on the civil-time/optional-input PR, not on deployed main.

## Explicit preliminary routes
`POST /natal_date_only` and `POST /bazi_date_only` accept an integer `year`, `month`, `day` and a valid IANA `tz_str`; coordinates may be supplied as an optional pair. Example: `{"year":2000,"month":1,"day":1,"tz_str":"Etc/UTC"}`. Do not send hour or minute to these routes. The existing exact-time API remains compatible, and does not fall back to a guessed time.

- **SYS-01:** Sun/Moon samples at named instants of the civil day. These are not exact natal degrees, a calculated range, or evidence for houses, angles or aspects. The response labels blocked calculation groups.
- **SYS-04:** year/month pillars over the actual civil day. If a solar term changes the result during that day, year and month alternatives are paired and timestamped. Day, hour, Day Master, Ten Gods and luck periods remain blocked as applicable; an unresolved day rollover convention is not chosen for the owner.
- Invalid/skipped days and ambiguous or nonexistent midnight boundaries fail explicitly. An ordinary 23- or 25-hour civil day with unambiguous endpoints remains valid.
- These endpoints are preliminary sources. Client route selection and the application acceptance rule B3 still require their own wiring and tests.

## Solar return
`/predictive` reports the latest solar return at or before the target instant in UTC. It does not change the existing forecast target defaults. For reproducible use, explicitly send `target_date`, `target_time` and `target_tz`. A single response is not a forecast-period scan.

## Local tests
Install requirements-test.txt then run `python -m unittest discover -s tests -v`. Test cases use synthetic profiles.
