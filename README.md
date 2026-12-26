# Steam DWH

Un mic data warehouse cu date publice de pe Steam: extracție în Python, stocare în Postgres, transformări cu dbt, orchestrare cu Airflow, totul în Docker.

> **Status:** la început. Documentul se schimbă pe parcurs, în funcție de ce date găsim.

## Scop

**Întrebarea principală:** cum influențează reducerile numărul de jucători și recenziile unui joc?

Concret:

1. Câți jucători în plus are un joc în timpul unei reduceri, față de restul perioadei?
2. Cât din creștere rămâne la 7 și la 14 zile după ce se termină reducerea?
3. Vin mai multe recenzii în timpul reducerii, și sunt mai bune sau mai slabe?

Începem cu întrebarea 1, dusă cap-coadă, apoi le adăugăm pe celelalte.

**Ce nu putem spune din aceste date:**

- că reducerea a *cauzat* creșterea: poate coincide cu sărbători sau update-uri
- cum era înainte de reducerile deja începute la prima colectare
- câte copii s-au vândut

Proiectul e și un exercițiu practic de Airflow și dbt.

## Surse de date

Toate endpointurile de mai jos au fost testate pe 2026-12-26 și merg fără cheie API.

| Date | Endpoint | Frecvență propusă | Istoric |
|---|---|---|---|
| Top 100 jocuri | `GET https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/` | zilnic | nu |
| Jucători online | `GET https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid=730` | la oră | nu |
| Prețuri | `GET https://store.steampowered.com/api/appdetails?appids=730,1245620&cc=ro&filters=price_overview` | zilnic | nu |
| Detalii joc | `GET https://store.steampowered.com/api/appdetails?appids=1245620&cc=ro` | săptămânal | nu |
| Recenzii agregate | `GET https://store.steampowered.com/appreviewhistogram/1245620?l=english` | zilnic | lunar, plus ultimele 30 de zile pe zi |

„Nu” înseamnă că endpointul dă doar starea curentă: ce nu colectăm la timp se pierde.

### Ce știm despre răspunsuri

- **Top 100:** `rollup_date` spune pentru ce zi e clasamentul. Pe 26 decembrie era 25 decembrie.
- **Jucători online:** un singur joc per request. Pentru un `appid` inexistent răspunde cu HTTP 404 și `result: 42`. La fel și pentru unele jocuri reale: pe 26 decembrie, Deadlock (`1422450`) era pe locul 7 în top 100, dar nu avea număr de jucători. Păstrăm și acest răspuns în `raw`. Nu include jucătorii care nu sunt conectați la Steam.
- **Prețuri:**
  - Merg mai multe jocuri într-un request; am testat cu 100.
  - Valorile sunt în cenți: `3899` înseamnă 38,99 €. Pentru `cc=ro` moneda este EUR.
  - Când nu există preț, `data` este o listă goală `[]`, nu un obiect. Așa era la 36 din cele 100 de jocuri, de exemplu la CS2, care e gratuit.
- **Detalii joc:** un singur joc per request. Cu mai multe `appids` și fără `filters=price_overview` răspunde cu HTTP 400.
- **Recenzii:** `rollups` conține istoricul (lunar la jocurile testate), iar `recent` ultimele 30 de zile. Datele calendaristice sunt timestamp Unix.

### Limite și riscuri

- Steam Web API permite cel mult 100.000 de apeluri pe zi, conform termenilor de utilizare. Jucătorii online pentru 100 de jocuri, la oră, înseamnă 2.400 de apeluri pe zi.
- Pentru endpointurile de pe `store.steampowered.com` nu am confirmat o limită. Facem pauze între requesturi și retry.
- Pentru top 100, `appdetails` și `appreviewhistogram` nu am găsit documentație oficială Valve. Se pot schimba fără anunț, deci păstrăm răspunsul brut în `raw`.
- Endpointul de recenzii individuale (`appreviews`) este documentat, dar la testele noastre a întors HTML în loc de JSON. Nu îl folosim deocamdată.

### Documentație

- [ISteamUserStats](https://partner.steamgames.com/doc/webapi/ISteamUserStats): documentația oficială pentru jucătorii online
- [Steam Web API](https://steamcommunity.com/dev): pagina generală
- [Termeni de utilizare](https://steamcommunity.com/dev/apiterms): de recitit înainte să publicăm date sau un dashboard
- [Recenzii (`appreviews`)](https://partner.steamgames.com/doc/store/getreviews): documentația oficială
- [Storefront API](https://wiki.teamfortress.com/wiki/User:RJackson/StorefrontAPI): documentație neoficială
- [Steam Web API, listă de metode](https://steamapi.xpaw.me/): documentație neoficială

## Arhitectură

```text
Steam API -> Python -> Postgres raw (JSONB) -> dbt staging -> dbt marts
             \______________ orchestrat de Airflow ______________/
```

**Abordare ELT:** fiecare răspuns se salvează în `raw` exact cum vine de la Steam, separat pe endpoint, împreună cu adresa, parametrii, codul HTTP și ora colectării. Alegerea câmpurilor, curățarea și combinarea datelor se fac doar în dbt.

| Componentă | Alegere |
|---|---|
| Extracție | Python 3.14, `requests` |
| Biblioteci Python | uv, rulat în container |
| Warehouse | Postgres |
| Transformări | dbt |
| Orchestrare | Airflow 3 |
| Rulare | Docker Compose |

## Mediu de lucru

Totul rulează în containere. Pe calculator sunt necesare doar git, Docker (cu Compose) și `make`.

### Imagini Docker

| Imagine | La ce o folosim |
|---|---|
| `ghcr.io/astral-sh/uv:python3.14-bookworm-slim` | rulează uv din `makefile`; va fi și baza imaginii de extracție |

Imaginea este publicată de Astral și conține uv și Python 3.14, peste Debian 12 (bookworm), în varianta redusă (slim). Imaginile pentru Postgres și Airflow se adaugă aici când le alegem.

**De ce Python 3.14:** la verificarea din 2026-12-26, Airflow 3.4.1 nu suporta Python 3.15. Folosim aceeași versiune peste tot, pentru că Airflow va rula și codul de extracție.

### Comenzi

| Comandă | Ce face |
|---|---|
| `make` sau `make help` | afișează comenzile disponibile |
| `make init` | creează `pyproject.toml`; se rulează o singură dată, la începutul proiectului |
| `make add pkg=requests` | adaugă o bibliotecă în `pyproject.toml` și `uv.lock` |
| `make build` | construiește imaginea (după ce există `Dockerfile` și `compose.yaml`) |
| `make run` | rulează extracția (după `make build`) |

După `make add` este nevoie de `make build`, pentru că bibliotecile se instalează în imagine.

### Documentație

- [uv](https://docs.astral.sh/uv/): documentația oficială
- [uv în Docker](https://docs.astral.sh/uv/guides/integration/docker/): imaginile disponibile și cum se folosesc
- [Imaginea uv pe GitHub Container Registry](https://github.com/astral-sh/uv/pkgs/container/uv): sursa folosită de noi
- [Imaginea uv pe Docker Hub](https://hub.docker.com/r/astral/uv): publicată tot de Astral

## Model de date (propunere)

| Tabel | Un rând reprezintă |
|---|---|
| `fct_player_counts` | un joc, la o oră |
| `fct_reviews` | un joc, într-o perioadă (de stabilit: zi sau lună) |
| `dim_game` | un joc (doar ultima valoare, SCD1) |
| `dim_game_price` | o versiune de preț a unui joc, cu `valid_from` și `valid_to` (SCD2) |
| `dim_date` | o zi |

`dim_game_price` vine dintr-un snapshot dbt: apare o versiune nouă când se schimbă `initial`, `final` sau `discount_percent`. Cu o colectare pe zi, data schimbării are o precizie de aproximativ o zi. Un snapshot șters nu se poate reface singur, deci răspunsurile zilnice rămân în `raw`.

## Durată și stocare

- Pipeline-ul rulează câteva săptămâni, nu la nesfârșit.
- Datele colectate stau în Postgres, într-un volum Docker, cu backup local prin `pg_dump`. Nu intră în git.

## Pași

- [ ] 1. Script de extracție în Python
- [ ] 2. Postgres în Docker și încărcare în `raw`
- [ ] 3. Airflow și DAG-urile
- [ ] 4. dbt: staging, marts, teste, snapshot
- [ ] 5. dbt rulat din Airflow
- [ ] 6. CI, dashboard și README final

## De decis

- Ce jocuri urmărim: top 100 din fiecare zi sau o listă care doar crește? Cu prima variantă, un joc ieșit din top rămâne cu goluri în date.
- Unde rulează pipeline-ul: cât timp calculatorul e oprit, pierdem jucătorii online din orele respective.
- Cum păstrăm recenziile: istoricul lunar și cel zilnic au granularități diferite.
