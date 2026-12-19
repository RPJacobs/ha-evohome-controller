# Evohome Controller · protocolwiki 1.6.4

[English](https://github.com/deWethouder/ha-evohome-controller/wiki/Home) · **Nederlands**

Deze pagina's beschrijven wat versie 1.6.4 in Home Assistant leest, beslist en verstuurt. Ze vormen geen volledige RAMSES-specificatie. Alle voorbeeldadressen, tijden en temperaturen zijn synthetisch. Gebruik de voorbeelden uitsluitend voor offline analyse.

| Leesroute | Vraag |
| --- | --- |
| [Installatie en herstel](https://github.com/deWethouder/ha-evohome-controller/blob/main/README.nl.md) | Welke onderdelen zijn nodig en hoe keer ik veilig terug naar de fysieke regeling? |
| [Pakketten](https://github.com/deWethouder/ha-evohome-controller/wiki/Pakketten) | Wat betekenen de adressen, bytes en echo's? |
| [Overdracht](https://github.com/deWethouder/ha-evohome-controller/wiki/Overdracht) | Wie regelt er, wanneer neemt HA over en welk doel blijft geldig? |
| [Warmtevraag](https://github.com/deWethouder/ha-evohome-controller/wiki/Warmtevraag) | Wanneer telt een knop mee en wat bewijst de terugmelding van de ketel? |

## Rollen en gegevensstroom

| Rol | Gegevens naar HA | Verkeer vanuit HA |
| --- | --- | --- |
| RAMSES CC | Configuratie, actueel schema van apparaten, entiteitsregister en pakketlog | Zoneacties tijdens volgen |
| MQTT-gateway `18:` | Ontvangen RF-berichten op `rx`, gateway-echo in het log | JSON via `tx` met een volledig RAMSES-bericht |
| EvoTouch `01:` | Doelen, temperaturen, systeem- en zonemodus | Modusvragen vanaf de gateway. Tijdens lokale regeling neemt HA dit controlleradres over. |
| Voeler `03:`, `22:` of HR92 `04:` | Temperatuur, voor HR92 ook vraag, raam en verzoeken | Groepsberichten met doelen en temperaturen, gericht synchronisatieantwoord |
| Vervangende HA-sensor | Toestand in °C en tijd van laatste rapportage | De lokale zender gebruikt de waarde in de temperatuurreeks |
| HCE80 `02:` | Eigen systeemvraag | Geen aansturing van groepen of pomp |
| BDR91 `13:` | Relaisfeedback | Mogelijke reactie op uitgezonden systeemvraag, geen directe relaisopdracht |

De configuratie bewaart een momentopname van de gekozen topologie. `topology.choices` combineert het levende schema en de configuratie van RAMSES CC per zone. Tijdens bedrijf gebruikt `Local` de opgeslagen koppelingen. Controleer ze opnieuw na vervanging of herindeling van apparaten.

## Twee lezers met verschillende doelen

**Passieve waarneming.** De HA-coördinator leest elke 30 s via `reader.read_log` maximaal de laatste 512 KiB van zowel het nieuwste datumarchief als het actieve log. Onvolledige regels aan de randen vallen weg. `analyze` meet installatiewaarden en `observations.decode` reconstrueert onder andere zonenamen en veranderingen. De passieve parser heeft eigen filters. Zo kan een gericht 3150-bericht een koppeling ondersteunen terwijl de actieve parser voor die vraag een specifiek adrespatroon verlangt.

**Actieve regeling.** `Local.tick` loopt elke 5 s en ook na wijzigingen en geplande synchronisatie. Een bezette vergrendeling slaat een tick over. `local_zones.inspect` scant recente ongecomprimeerde bestanden met prefix `packet_log.log`, wijzigingstijd maximaal 4.800 s oud. Per regel geldt een leeftijd vanaf −2 tot minder dan 4.800 s. De snelle MQTT-route signaleert terugkeer en kan synchronisatievragen beantwoorden. De controle van uitgaande berichten leest alleen de laatste 32 KiB van het actieve bestand.

## Bewijs en grenzen

| Waarneming | Wat de code ervan maakt | Wat onzeker blijft |
| --- | --- | --- |
| Negatieve RSSI bij het controlleradres | Aanwijzing voor een aanwezige EvoTouch | Identiteit van de fysieke zender en volledigheid van ontvangst |
| Exacte regel met `...` | Echo van een aangeboden bericht | Ontvangst of uitvoering door een knop |
| Twee vragen van dezelfde knop en stilte na controle | Mogelijkheid tot snelle overname | Of de fysieke controller echt uit staat |
| Positieve vraag, kort daarna relais aan | Tijdverband tussen twee berichten | Oorzaak, branderbedrijf en waterstroming |

De geteste broncombinatie voor 1.6.3 is HA 2026.12.2, RAMSES CC 0.61.4 en `ramses-rf==0.61.4`. De timings hieronder komen uit de [componentcode](https://github.com/deWethouder/ha-evohome-controller/tree/HEAD/custom_components/evohome_controller). De [offline tests](https://github.com/deWethouder/ha-evohome-controller/tree/HEAD/tests) controleren synthetische scenario's. De genoemde tijden zijn beslisgrenzen in software. Belasting, logvertraging en pakketverlies beïnvloeden het werkelijke tijdstip.
