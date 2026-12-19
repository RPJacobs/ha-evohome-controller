# Pakketten en transport in 1.6.4

[English](https://github.com/deWethouder/ha-evohome-controller/wiki/Packets) · **Nederlands**

[Wiki](https://github.com/deWethouder/ha-evohome-controller/wiki/Start-NL) · [Overdracht](https://github.com/deWethouder/ha-evohome-controller/wiki/Overdracht) · [Warmtevraag](https://github.com/deWethouder/ha-evohome-controller/wiki/Warmtevraag)

## Van MQTT naar pakketlog

De basis is `<mqtt_topic zonder afsluitende slash>/<mqtt_hgi_id>`. HA abonneert zich op `/rx` en publiceert op `/tx` met QoS 0 en zonder retain. De ontvanger slaat retained berichten over. Het JSON-veld `msg` bevat spatiegescheiden tekst. Een fictieve ontvangst en bijbehorend antwoord bij 100 s resterende tijd zijn hieronder weergegeven.

```json
{"msg":"-47 RQ --- 04:900011 01:900001 --:------ 1F09 001 00"}
```

```json
{"msg":"RP --- 01:900001 04:900011 --:------ 1F09 003 0003E8"}
```

Het pakketlog voegt een tijdstempel toe. Twee onafhankelijk geconstrueerde logregels illustreren ontvangst en echo.

```text
2030-01-01T10:00:00+00:00 -47 I --- 04:900011 --:------ 01:900001 3150 002 0164
2030-01-01T10:00:01+00:00 ... I --- 01:900001 --:------ 01:900001 0008 002 FC64
```

| Veld, geteld vanaf 1 | Interpretatie in de actieve loglezer |
| --- | --- |
| 1–2 | ISO-tijd met tijdzone en RSSI −120 t/m −1. `...` markeert een echo en telt bij `inspect` niet als ontvangen RF. |
| 3–4 | `I` mededeling, `RQ` verzoek, `RP` antwoord, `W` schrijfverkeer. Volgnummer vaak `---`, soms drie cijfers. |
| 5–7 | Bron, bestemming, derde adres. Bij eigen uitzending vaak bron / `--:------` / bron. Een knop kan op positie 7 het controlleradres noemen. Gericht verzoek doorgaans bron / ontvanger / `--:------`. |
| 8–10 | Code, lengte in **decimale bytes**, hexadecimale gegevens. De actieve radioparser vergelijkt de lengte met de gedecodeerde bytes. |

Een ontbrekend of afwijkend JSON-veld levert geen antwoord op. Voor `1F09` accepteert de MQTT-route acht velden of negen met een voorloopveld. De snelle controllerdetectie vereist negen velden met negatieve RSSI en een herkend werkwoord. Aanwezigheidsdetectie in het log kijkt al naar bron en signaal voordat de specifieke payload is gedecodeerd.

## Codes die de regeling gebruikt

`zz` is een zonebyte (00–0B), `tttt` een temperatuur in honderdsten °C, meest significante byte eerst. Voor vraag is `pp` een byte van 00 tot C8, gedeeld door twee voor procenten. `xx` wordt in het genoemde pad niet geïnterpreteerd.

| Code | Richting | Payload en verwerking |
| --- | --- | --- |
| `1F09` | Lokale controller → groep | `FF073F` bij synchronisatie. 0x073F = 1855, passend bij 185,5 s in de planner. |
| `1F09` | Bekende HR92 → controller → HR92 | `RQ 00` gevolgd door gericht `RP 00rrrr`. Resterende tijd afgerond op tienden seconde. |
| `2309` | Controller → zones of controller → aanvrager | Een of meer `zztttt` voor doelen. Volger accepteert 0–40 °C. Een doel alleen bevestigt geen modus. |
| `30C9` | Controller → zones | Reeks `zztttt` voor temperaturen, signed 16-bit. Bij volgen accepteert de weergave −20 tot 55 °C. |
| `30C9` | Gekoppelde voeler of knop → eigen uitzending | Eén blok met index 01 voor type 03, anders 00. Deze index is hier geen kamerkeuze. Radiofilter −10 tot 45 °C, lokale regeling −5 tot 40 °C. |
| `2349` | Gateway → EvoTouch | `RQ zz00` voor modus of aanwezigheid. |
| `2349` | EvoTouch → groep of aanvrager | `I` of `RP`, 7 of 13 bytes met doel en modus. Zie Overdracht. |
| `2E04` | EvoTouch → HA | Eerste byte voor weergave. 0 automatisch, 1 verwarming uit, 2 eco/boost, 3 afwezig, 4 vakantie, 6 vrije dag, 7 aangepast. Onbekende code blijft numeriek. |
| `3150` | HR92 → controller op adrespositie 7 | `zzpp` voor vraag. Bron en zone moeten bij elkaar horen. |
| `12B0` | HR92 → controller op adrespositie 7 | `zz00xx` dicht, `zzC8xx` open, overige waarden onbekend. |
| `0008` | HCE80 of controller → groep | `FCpp` voor systeemvraag. De lokale zender gebruikt alleen de controllerrol voor radiatorvraag. |
| `3EF0` | BDR91 → eigen uitzending | `0000xx` uit, `00C8xx` aan. Andere waarden in de tweede byte leveren geen geldige toestand op. |
| `0004` | Controller → passieve lezer | 22 bytes, zone in byte 1, naam uit bytes 3–22 tot nulbyte, Latin-1. Installatie gebruikt namen uit de gekozen topologie. |
| `0004`, `313F`, `0100` | HR92 → controller | Specifieke verzoeken tellen voor snelle overdracht. Deze integratie beantwoordt die verzoeken zelf niet. |

## Voorbeeld van een lokale cyclus

Zone A (00) heeft als doel 20 °C en meet 19,5 °C. Zone B (01) vraagt 16 °C maar mist een actuele meting.

```text
I --- 01:900001 --:------ 01:900001 1F09 003 FF073F
I --- 01:900001 --:------ 01:900001 2309 006 0007D0010640
I --- 01:900001 --:------ 01:900001 30C9 003 00079E
```

De doelen zijn 0x07D0 = 2000 en 0x0640 = 1600. De temperatuur is 0x079E = 1950. Bij ontbrekende metingen vervalt alleen het betreffende temperatuurblok. Zonder geldige temperaturen vervalt het hele 30C9-bericht. Alle doelen blijven aanwezig.

- Na een volledige cyclus plant HA de volgende synchronisatie op 185,5 s vanaf de start. Een veranderd doel veroorzaakt tussentijds een nieuwe doelenreeks met beschikbare temperaturen. Alleen een temperatuurwijziging wacht tot de volgende cyclus.
- Voor elk bericht controleert HA opnieuw op een fysieke controller. Voor de reeks wacht HA maximaal 24 rondes van 250 ms plus leestijd op exacte echo's. Een mislukte update pauzeert de regeling en stelt een nieuwe poging 60 s uit. De update zelf heeft een time-out van 16 s.
- Een gericht antwoord op 1F09 vereist actieve lokale regeling, een bekende knop, meer dan 1 en maximaal 186 s tot de synchronisatie en minstens 2 s tussen geaccepteerde verzoeken per knop. Na de aanwezigheidscontrole wordt de resterende tijd opnieuw bepaald. Dit antwoord heeft geen eigen echowachtlus.

Bronnen in de component zijn `local_runtime.py`, `local_zones.py`, `follower.py`, `observations.py` en `adapters.py`.
