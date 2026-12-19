# Overdracht en zonemodus in 1.6.4

[English](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover) · **Nederlands**

[Wiki](https://github.com/deWethouder/ha-evohome-controller/wiki/Start-NL) · [Pakketten](https://github.com/deWethouder/ha-evohome-controller/wiki/Pakketten) · [Warmtevraag](https://github.com/deWethouder/ha-evohome-controller/wiki/Warmtevraag)

## Van lokale regeling naar volgen

Bij een nieuwe configuratie is de zender uit. De eerste update bij het laden draait zonder publicatie. De opgeslagen stand van de regeling en `follow_touch` blijven bij een herstart behouden. Ingeschakeld betekent dat de integratie zelf tussen rollen kan wisselen.

1. `Monitor.detect` reageert op echte ontvangst van het gekozen controlleradres via MQTT of het pakketlog. De lokale doelreeks wordt ongeldig, een proef stopt en actieve radiatorvragen worden gewist. De weergave kan nog maximaal 180 s eerdere waarden tonen. Controleer `wacht_op_evotouch` om overgenomen schermwaarden te herkennen.
2. Bij volgen worden lokale handmatige wijzigingen en de openstaande lokale radiatornulmelding gewist. HA laat de regeling aan de EvoTouch. Een eerder ingeschakelde continue radiatorfunctie kan na lokale hervatting opnieuw actief worden.
3. Bij een nieuwe terugkeer tijdens ingeschakeld bedrijf kan HA per unieke gekoppelde RF-voeler één oorspronkelijke 30C9 herhalen. De vervangende HA-sensor en controller zijn uitgesloten. Alleen geldige oorspronkelijke berichten van typen 03, 04 of 22 van maximaal 3.900 s oud komen in aanmerking. Tussen herhalingen zit minimaal 2 s. De originele afzender en volgnummer blijven staan. Een herhaling bewijst geen nieuwe meting.
4. Normale modusvragen vereisen controllerontvangst korter dan 120 s geleden. Er geldt minimaal 5 s tussen vragen en 30 s per zone. Een bekende modus jonger dan 300 s zonder openstaande wijziging wordt overgeslagen, net als een open raam. Herhalingen en controles op wegvallen kunnen voorrang krijgen.

## Wanneer hervat HA?

**Verlies van ontvangst kan op afwezigheid lijken.** Gebruik deze logica nooit als enige beveiliging tegen twee regelaars. De langzame en snelle controles gelden voor een eerder gevolgde controller. Bij een nieuwe lokale start zonder waargenomen controller doorloopt HA deze controles niet eerst.

| Pad | Voorwaarden en volgorde |
| --- | --- |
| Lokale start | RAMSES CC geladen, zender aan, geen actuele controller na de geldige grens, minimaal het kleinste van twee en het aantal zones aan verschillende bekende RF-bronnen in de laatste 420 s. Dit zijn apparaten, geen garantie op dekking per zone. |
| Normale hervatting | Bij aanhoudende stilte vraagt de gateway 2349 voor de eerste gesorteerde zone vanaf 255 s en 345 s. Per controle maximaal 10 × 200 ms plus leestijd voor een eigen echo. Minimaal 30 s tussen pogingen en minstens 15 s na de tweede echo. Hervatting pas bij minstens 420 s stilte, voldoende bekende bronnen en RF jonger dan 180 s. |
| Snelle hervatting | Minstens twee bekende bronnen en twee geldige RF-apparaten in het korte venster van 90 s, recente RF en geladen RAMSES CC. Eén knop moet na de laatste controllerwaarneming en herstartgrens minstens twee verzoeken doen met ten minste 5 s ertussen. Wacht minstens 5 s na de laatste vraag. Na een geslaagde 2349-zendecho kan HA bij uitblijven van de controller **5–15 s na die echo** overnemen. Dit pad kan vóór 420 s aflopen. |
| Afbreken | Nieuwe controllerontvangst maakt een lopende controle ongeldig. Bij onvoldoende ontvangst vervalt de snelle controle. Verlies van de geladen RAMSES-configuratie of alle bekende bronnen wist de normale controles en herstart de stilteklok. |

Geldige snelle verzoeken zijn gericht van een gekoppelde HR92 naar de gekozen controller met leeg derde adres. Het volgnummer is `---` of drie cijfers. De exacte combinaties zijn `0004 002 zz00`, `1F09 001 00`, `313F 001 00`, `0100 001 00` en `0100 005 006E6CFFFF`. Twee herlezingen met dezelfde tijdstempel vormen samen één poging.

Bij overname slaat HA de laatst beoordeelde controllerwaarneming op als `touch_cutoff`. Die grens geldt alleen als ze positief is en uiterlijk op `local_since` ligt en die starttijd niet in de toekomst ligt. Dit voorkomt dat dezelfde oude logregel de overname terugdraait. Komt de controller tijdens opslaan terug, dan herstelt de code de volgstand. Ook vlak vóór uitzending leest HA het actieve log opnieuw.

## 2349 en de levensduur van een wijziging

Payload in bytevolgorde is zone, twee bytes doel in honderdsten, modus, drie bytes duur en eventueel zes bytes eindtijd. Onderstaande waarden gelden voor Zone A op 19 °C (0x076C). De voorbeelden zijn payloads zonder RF-kop.

| Modus | Voorbeeld | Interpretatie door de volger |
| --- | --- | --- |
| 00 | `00076C00FFFFFF` | Schema. Geen handmatige overname. |
| 01 | `00076C01FFFFFF` | Tot volgende wisseling |
| 02 | `00076C02FFFFFF` | Permanent op de EvoTouch |
| 03 | `00076C0300001E` | 30 minuten vanaf pakkettijd, duur als geheel getal in minuten |
| 04 | `00076C04FFFFFF1E12010107EE` | Tot 1 januari 2030, 18.30 lokale tijd. Minuut, uur met masker 0x1F, dag, maand en tweebytejaar. |

Een ongeldige datum, verkeerde lengte of combinatie van modus en duur levert geen bevestigde modus op. Bij modus 03 is FFFFFF geen geldige duur. De code beoordeelt het doel afzonderlijk.

- De weergave gebruikt normaal gegevens jonger dan 420 s. Een bevestigde modus kan een doel tot en met 900 s na bevestiging behouden, mits de eventuele eindtijd nog niet is bereikt. Dit verlengt de temperatuurmeting niet.
- `handover.reconcile` verwerkt pakketten op tijd, voorbij de laatst verwerkte toestand en de grens na hervatting of raamsluiting. Een gelijke 2309 vernieuwt de modus niet. Een afwijkend doel kan de modus laten vervallen. Een strijdig vertraagd 2349-antwoord overschrijft een al bekend ander doel niet.
- Een HA-wijziging tijdens volgen vereist een recente EvoTouch en de ingeschakelde RAMSES-klimaatentiteit van dezelfde configuratie. De actie is `ramses_cc.set_zone_mode` met `advanced_override` en `setpoint`, of `ramses_cc.reset_zone_mode`. De aanroep heeft 12 s time-out. De eerste 30 s filtert de volger berichten die de verwachte wijziging niet bevestigen. Een geslaagde serviceaanroep alleen volstaat niet.
- Bij overdracht tellen uitsluitend bevestigde modi 1–4 met een doel van 5–22 °C in halve graden en zonder open raam. De lokale eindtijd wordt de **eerstvolgende lokale schemawisseling per zone**, ook voor een permanente of tijdelijke EvoTouch-modus. De oorspronkelijke eindtijd bepaalt alleen of de modus bij overdracht nog geldig is. Een expliciete 5 °C kan dus meegaan, een raamblokkade niet.
- De systeemmodus is een weergaveveld. Ga er niet van uit dat bijvoorbeeld vakantie of verwarming uit wordt overgenomen in het HA-programma.

De beslissingen zijn te volgen in `follower.Monitor`, `handover.py`, `local_zones.plan` en `local_runtime.Local`. De tests in `test_touch_transfer.py` simuleren onder meer het terugkeren tijdens opslag, afgebroken controles en de grenzen van overdracht.
