# SCALDOSE · Scaldis Oil Spill Evaluation (webversie)

Olieverontreinigingssimulator voor de Schelde, van Wintam tot de Bocht van Bath. Dit is de websiteversie van de simulator, bedoeld voor testers zonder Claude-account. De AI-functies werken hier via een Cloudflare-functie met de API-sleutel van de beheerder.

## Opbouw

| Map | Inhoud |
| --- | --- |
| `public/` | De website: `index.html`, kaart (`map.json`), bodem (`depth.png`), stromingsatlas (`curatlas.json`) en live gegevens (`feed.json`) |
| `functions/api/claude.js` | Cloudflare Pages Function op `/api/claude`: stuurt de vragen van de AI-adviseur door naar de Claude API |
| `feed/feed.py` | Haalt waterstanden (Rijkswaterstaat), wind (Open-Meteo / MET Norway), afvoer (Waterinfo.be) en watertemperatuur op |
| `.github/workflows/feed.yml` | Draait `feed.py` elke 3 uur en zet het resultaat in `public/feed.json` |
| `tools/` | `web-shim.js` vervangt de artifactdiensten van Claude; `make_web.py` maakt `public/index.html` uit de artifactversie |

## Eenmalig instellen

1. **Cloudflare Pages**: Workers & Pages → Create → Pages → Connect to Git → kies deze repo.
   - Framework preset: None
   - Build command: `npm install`
   - Build output directory: `public`
2. **Geheimen** (Pages-project → Settings → Variables and Secrets, type *Secret*, voor Production):
   - `ANTHROPIC_API_KEY`: je API-sleutel van console.anthropic.com
   - `ACCESS_CODE`: de code die je aan testers geeft
3. **Daglimiet** (aangeraden): maak een KV-namespace (Workers & Pages → KV), koppel ze aan het Pages-project als binding `LIMITS` (Settings → Bindings). Optioneel `DAILY_LIMIT` (standaard 300 aanroepen per dag, alle testers samen).
4. Na het instellen van geheimen en bindings: **Deployments → Retry deployment**, zodat ze actief worden.
5. **Live feed**: GitHub → Actions → *Live feed* → *Run workflow* om meteen een verse `feed.json` te maken. Daarna loopt hij elke 3 uur vanzelf.

Optioneel: `MODEL` (standaard `claude-opus-5-5`) en `EFFORT` (`low`, `medium` of `high`, standaard `medium`).

## Kosten

Elke vraag aan de AI-adviseur is één of meer aanroepen van de Claude API (Claude rekent tussendoor scenario's door). Reken op enkele cent tot ongeveer 30 cent per vraag, afhankelijk van hoeveel scenario's Claude doorrekent. Zet in console.anthropic.com ook een maandlimiet op je API-account.

## De simulator bijwerken

De artifactversie op claude.ai blijft de bron. Na een wijziging daar:

```bash
python3 tools/make_web.py pad/naar/artifact/index.html
git add public/index.html && git commit -m "Sim bijgewerkt" && git push
```

## Verschillen met de artifactversie

- Live gegevens komen uit `public/feed.json` in plaats van de artifactdatabank.
- Wijzigingen in de middelenbibliotheek blijven in de browser van de tester.
- De AI-functies vragen één keer een toegangscode en gebruiken de API-sleutel van de beheerder.
