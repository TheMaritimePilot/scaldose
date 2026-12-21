# SCALDOSE · Scaldis Oil Spill Evaluation (webversie)

Olieverontreinigingssimulator voor de Schelde, van Wintam tot de Bocht van Bath. Dit is de websiteversie van de simulator, bedoeld voor testers zonder Claude-account. De AI-functies werken hier via een Cloudflare-functie met de API-sleutel van de beheerder.

## Opbouw

| Map | Inhoud |
| --- | --- |
| `public/` | De website: `index.html`, kaart (`map.json`), bodem (`depth.png`), stromingsatlas (`curatlas.json`) en live gegevens (`feed.json`) |
| `src/worker.js`, `src/claude.js` | Cloudflare Worker: serveert `public/` en beantwoordt `/api/claude` door de vragen van de AI-adviseur door te sturen naar de Claude API |
| `wrangler.jsonc` | Instellingen van de Worker (naam, statische bestanden, model) |
| `feed/feed.py` | Haalt waterstanden (Rijkswaterstaat), wind (Open-Meteo / MET Norway), afvoer (Waterinfo.be) en watertemperatuur op |
| `.github/workflows/feed.yml` | Draait `feed.py` elke 3 uur en zet het resultaat in `public/feed.json` |
| `tools/` | `web-shim.js` vervangt de artifactdiensten van Claude; `make_web.py` maakt `public/index.html` uit de artifactversie |

## Eenmalig instellen

1. **Cloudflare**: Workers & Pages → Create → Import a repository → kies deze repo.
   - Build command: `npm install`
   - Deploy command: `npx wrangler deploy`
   - Path: `/`
2. **Geheimen** (Workers & Pages → scaldose → Settings → Variables and Secrets, type *Secret*):
   - `ANTHROPIC_API_KEY`: je API-sleutel van console.anthropic.com
   - `ACCESS_CODE`: de code die je aan testers geeft
   Geheimen blijven bewaard bij elke nieuwe deploy.
3. **Daglimiet** (optioneel): maak een KV-namespace (Storage & Databases → KV) en zet ze in `wrangler.jsonc` als `kv_namespaces` met binding `LIMITS`. Optioneel `DAILY_LIMIT` als geheim of variabele (standaard 300 aanroepen per dag, alle testers samen). Zet daarnaast een maandlimiet in console.anthropic.com.
4. **Live feed**: GitHub → Actions → *Live feed* → *Run workflow* om meteen een verse `feed.json` te maken. Daarna loopt hij elke 3 uur vanzelf; elke update zet een nieuwe deploy in gang.

Model en effort staan in `wrangler.jsonc` onder `vars` (`MODEL`, `EFFORT`).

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
