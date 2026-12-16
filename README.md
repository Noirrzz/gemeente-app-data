# gemeente-app-data

Kleine databestanden voor de gemeente-app (Brightpark), elk uur automatisch bijgewerkt.

- `werk/<gemeente>.json` — werkzaamheden en wegafsluitingen in de buurt, uit de NDW-planningsfeed (open data, bron: Melvin).
- `gemeenten.json` — welke gemeenten, met hun middelpunt en straal. Een gemeente toevoegen = een regel erbij.
- `werk.py` — het script; `.github/workflows/werk.yml` — draait het elk uur.

Bron: NDW open data, https://opendata.ndw.nu
